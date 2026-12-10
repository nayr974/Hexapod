"""BRIEF 707: taste comes from what it has spent itself on, and from its opinions.

`personality.md` 5.3 (tastes and opinions) and 3.5 (the moment's gate). Ryan,
2026-11-29: "give tastes a new source. What would make sense?" The taste term
of 698's gain read `mind.appraisal`, whose writer was retired by design on
2026-10-10 (task 136 D2; decisions 49, 71, 173), so it read "no source" and
was 1.0 on every want (705). The appraiser stays retired. The term now has two
sources, and neither is a model call at the gate.

**(1) WHAT IT HAS SHOWN IT CARES ABOUT IS WHAT IT HAS SPENT ITSELF ON.** A want
that comes from a record -- a topic, a curiosity (a page's question is one), a
goal -- carries that record's id (`record_of`), and the gate reads the
record's own history by that id, with no text matching (`history`): the
passes and research steps spent on it, how often it was reinforced, how many
days it has been returned to, and whether he engaged when it was last raised.
`taste_of_history` turns that into a taste (planning's ruling on 707: spend
only ever raises it, from neutral; being left unanswered is the only way
below):

    spent = ln(1 + passes + steps) + REINFORCED_W x ln(1 + reinforced)
            + ln(days) + ENGAGED_W x [taken up]
    x     = spent / SPENT_SCALE
    taste = x / (1 + x)  -  UNANSWERED_DROP x [left unanswered]

A record with no history (no work, no step, no reinforcement, one day, never
raised) spends 0 and reads 0: neutral, x1.0 at the gate. Every count enters
through a logarithm, so a doubling of any one of them adds the same to
`spent` wherever it starts, and only adds: none is a cap or gates anything,
and `x / (1 + x)` never reaches 1, so nothing saturates. `SPENT_SCALE` keeps
the first build's top: the largest spend of the 320 records that were wants
on gx10-1 in the fourteen days to 2026-11-30 (bench/707) reads +0.7665, as it
did. Left unanswered when last raised, the taste drops by `UNANSWERED_DROP`
(that same top), so such a record is below neutral unless its spend passes
the population's largest, and the lowest any record can read is -0.7665 (a new
record left unanswered): x0.847 at the gate, the mirror of the top's x1.153.

**(2) FOR A WANT WITH NO RECORD, ITS OPINIONS, MATCHED BY MEANING.** A notice,
a connect, a ritual's greeting: its subject is embedded when the want is made
(`brain.mind_loop.want_taste`, never at the gate) and compared with the
opinion targets of `mind.opinions`, each embedded once; the nearest at or
above `OPINION_BAR` gives `opinion_taste` (its stance, weighed by its
evidence: `stance x n / (n + 1)`). The reading is kept in `STATE` under the
item's opaque ref, which the gate reads.

**SIGNED, AS 5.3 DESIGNS IT.** 5.3's tastes are "charges per target ...
applied live as a gain" and rule 139's term is `K_TASTE x charge`: a disliked
thing LOWERS readiness and a liked one raises it. A want with neither a record
nor a near opinion is 1.0 and says `none`; `no source` now means a fault (a
record the want names that cannot be read).

Pure functions over rows; the gate supplies the reads.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from typing import Any

from .common import DEFAULT_TZ, as_float, as_int, epoch, local_date

#: The row the opinion readings live in, keyed by the agenda item's ref
#: (`candidates.ref_for` of its ident: an opaque hash, never the subject).
STATE = "mind.want_taste"
WRITER = "mind.want_taste"
READINGS_KEY = "wants"

#: Where a want's taste came from, as its row says it.
SOURCE_RECORD = "record"
SOURCE_OPINION = "opinion"
#: Neither a record nor an opinion at or above the bar: 1.0.
SOURCE_NONE = "none"
#: A want with no record whose subject has not been embedded yet: 1.0.
SOURCE_UNMEASURED = "unmeasured"
#: A FAULT: the want names a record and it cannot be read. 1.0.
SOURCE_FAULT = "no source"

KIND_CURIOSITY = "curiosity"
KIND_GOAL = "goal"
CURIOSITY_PREFIX = "curiosity."
#: `goals.FINDING_KEY_PREFIX` and `goals.FINDING_GOAL_PREFIX`, spelled here so
#: this module stays a leaf (`goals` imports half the mind); a test holds them
#: equal.
FINDING_KEY_PREFIX = "mind.goals.finding:"
FINDING_GOAL_PREFIX = "mind.goals.findings_of:"
GOAL_ORIGIN = "goal"

#: The mapping's constants (bench/707/spent_707.py.txt, gx10-1 2026-11-30).
#: A reinforcement (a re-arm, a spike, a re-derivation, a join, a merge)
#: weighs half a pass; being taken up when last raised counts as a doubling of
#: the work. `SPENT_SCALE`: the population's largest spend, SPENT_TOP_SPENT,
#: reads the first build's top, `UNANSWERED_DROP` (x = top / (1 - top)).
REINFORCED_W = 0.5
ENGAGED_W = math.log(2.0)
UNANSWERED_DROP = 0.7665
SPENT_TOP_SPENT = 4.8787
SPENT_SCALE = SPENT_TOP_SPENT * (1.0 - UNANSWERED_DROP) / UNANSWERED_DROP

#: The opinion matcher's bar: cosine under bge-small (the store's embedder),
#: set from bench/707's labelled sample of 103 wants with no record (the 3
#: such agenda items, 50 notices and 50 connects): at 0.78, 10 of its 12
#: matches are right; at 0.74, 13 of 22. Between two unrelated opinion
#: targets the median cosine is 0.54 and the 99th percentile 0.72.
OPINION_BAR = 0.78


def _list(value: Any) -> list[Any]:
    if isinstance(value, str):
        import json

        try:
            value = json.loads(value)
        except ValueError:
            return []
    return [v for v in value if isinstance(v, Mapping)] if isinstance(value, list) else []


def _days(stamps: list[Any], tz: str) -> int:
    days = set()
    for stamp in stamps:
        at = epoch(stamp)
        if at is not None and at > 0:
            days.add(local_date(at, tz))
    return max(1, len(days))


def _upto(stamp: Any, now: float | None) -> bool:
    at = epoch(stamp)
    return now is None or at is None or at <= now


def curiosity_history(row: Mapping[str, Any], *, now: float | None = None,
                      tz: str = DEFAULT_TZ) -> dict[str, int]:
    """A curiosity's (a topic's) history: its pieces of work on distinct
    passes (`topics.work_count`'s rule), its progress steps (`log`), its
    reinforcements, and the days it was returned to. `now` counts only what
    happened by then (the replay); None counts all. Pure."""
    work = [w for w in _list(row.get("work")) if _upto(w.get("ts"), now)]
    log = [entry for entry in _list(row.get("log"))
           if _upto(entry.get("ts") or entry.get("at"), now)]
    reinforced = (max(0, as_int(row.get("times")) - 1) + as_int(row.get("spikes"))
                  + as_int(row.get("rederived")) + as_int(row.get("joined"))
                  + len([m for m in (row.get("merged") or ()) if isinstance(m, str)]))
    stamps = [w.get("ts") for w in work] + [entry.get("ts") or entry.get("at") for entry in log]
    stamps += [row.get(k) for k in ("first_seen", "created_at", "last_seen")
               if _upto(row.get(k), now)]
    return {"passes": len({str(w.get("pass")) for w in work}), "steps": len(log),
            "reinforced": reinforced, "days": _days(stamps, tz)}


def goal_history(goal: Mapping[str, Any], *, now: float | None = None,
                 tz: str = DEFAULT_TZ) -> dict[str, int]:
    """A goal's history: its passes (`log`), the steps it took (`steps_done`),
    its reinforcements (what it heard, and every source past the first), and
    the days it was returned to. Pure."""
    log = [e for e in _list(goal.get("log")) if _upto(e.get("at"), now)]
    steps = [e for e in _list(goal.get("steps_done")) if _upto(e.get("at"), now)]
    heard = [e for e in _list(goal.get("heard")) if _upto(e.get("at"), now)]
    sources = goal.get("from") if isinstance(goal.get("from"), list) else []
    stamps = [e.get("at") for e in (*log, *steps, *heard)]
    stamps += [goal.get(k) for k in ("created", "minted_at") if _upto(goal.get(k), now)]
    return {"passes": len(log), "steps": len(steps),
            "reinforced": len(heard) + max(0, len(sources) - 1), "days": _days(stamps, tz)}


def engagement(agenda_state: Mapping[str, Any] | None, *, family: str = "",
               topic_key: str = "") -> int:
    """Whether he engaged when it was last raised: +1 taken up, -1 left
    unanswered, 0 never raised (or not yet settled). The family's own record
    first (368: a take-up or a cooling of a spoken raise), else 310's cooling
    of the item's topic (a reply clears it, a silence cools it). Pure."""
    state = agenda_state if isinstance(agenda_state, Mapping) else {}
    fam = (state.get("families") or {}).get(family) if family else None
    if isinstance(fam, Mapping) and fam.get("raised_ts") is not None:
        taken = fam.get("taken_up_ts")
        if taken is not None and as_float(taken) >= as_float(fam.get("raised_ts")):
            return 1
        if fam.get("state") == "cooling":
            return -1
    row = (state.get("cooling") or {}).get(topic_key) if topic_key else None
    if isinstance(row, Mapping) and "factor" in row:
        if as_int(row.get("unanswered")) > 0:
            return -1
        if row.get("cooled_ts") is not None:
            return 1
    return 0


def spent(history: Mapping[str, Any]) -> float:
    """The module docstring's `spent`: 0 for no history, and only ever more.
    Being left unanswered is not spend (`taste_of_history`). Pure."""
    effort = max(0, as_int(history.get("passes"))) + max(0, as_int(history.get("steps")))
    return (math.log1p(effort)
            + REINFORCED_W * math.log1p(max(0, as_int(history.get("reinforced"))))
            + math.log(max(1, as_int(history.get("days"), 1)))
            + ENGAGED_W * (as_int(history.get("engaged")) > 0))


def taste_of_history(history: Mapping[str, Any], *, yield_factor: float = 1.0) -> float:
    """The taste of what it has spent itself on: 0 for no history, rising
    toward 1 with spend and never reaching it; less `UNANSWERED_DROP` when he
    left it unanswered, the only way below 0. BRIEF 712: the SPEND is scaled
    by the record's recent yield (`recent_yield.factor_of`, a quarter to 1),
    never the unanswered drop, so effort that found nothing fades toward
    neutral and never below it. Pure."""
    x = spent(history) * max(0.0, float(yield_factor)) / SPENT_SCALE
    return x / (1.0 + x) - UNANSWERED_DROP * (as_int(history.get("engaged")) < 0)


def opinion_taste(opinion: Mapping[str, Any]) -> float:
    """An opinion's taste in (-1, 1): its stance, weighed by its evidence
    (`n / (n + 1)`: one verdict a half, three three quarters). Pure."""
    stance = max(-1.0, min(1.0, as_float(opinion.get("stance"))))
    n = len([e for e in (opinion.get("evidence") or ()) if e is not None])
    return stance * n / (n + 1.0)


def record_of(meta: Mapping[str, Any] | None,
              item: Mapping[str, Any] | None = None) -> tuple[str, str] | None:
    """The record a want comes from, by id, or None: `(KIND_CURIOSITY, key)`
    for a topic or a curiosity (its `store_key` or `family`), `(KIND_GOAL,
    goal id)` for a goal's item (a finding's key, its `until_told`, or the
    goal's own id as the subject of a goal raise). `meta` is the candidate's,
    `item` the agenda row it was made from when there is one. Pure."""
    meta = meta if isinstance(meta, Mapping) else {}
    item = item if isinstance(item, Mapping) else {}
    keys = [str(src.get(k) or "") for src in (meta, item)
            for k in ("store_key", "family", "until_told")]
    for key in keys:
        if key.startswith(CURIOSITY_PREFIX):
            return KIND_CURIOSITY, key
        if key.startswith(FINDING_KEY_PREFIX):
            goal = key[len(FINDING_KEY_PREFIX):].rpartition("#")[0]
            if goal:
                return KIND_GOAL, goal
        if key.startswith(FINDING_GOAL_PREFIX) and key[len(FINDING_GOAL_PREFIX):]:
            return KIND_GOAL, key[len(FINDING_GOAL_PREFIX):]
    origin = str(meta.get("origin") or item.get("origin") or "")
    subject = str(item.get("subject") or meta.get("subject") or "")
    if origin == GOAL_ORIGIN and subject and not subject.startswith(("found ", "finished ")):
        return KIND_GOAL, subject
    return None


def find_goal(goals_state: Mapping[str, Any] | None, goal_id: str) -> Mapping[str, Any] | None:
    state = goals_state if isinstance(goals_state, Mapping) else {}
    for goal in [*(state.get("goals") or ()), *(state.get("archived") or ())]:
        if isinstance(goal, Mapping) and str(goal.get("id")) == goal_id:
            return goal
    return None


def record_reading(kind: str, key: str, *, read_row: Callable[[str], Any],
                   goals_state: Mapping[str, Any] | None,
                   agenda_state: Mapping[str, Any] | None, family: str = "",
                   topic_key: str = "", now: float | None = None) -> dict[str, Any]:
    """The taste of a want from a record, by the record's id: its history,
    its taste, and where it came from. `read_row(key)` reads a curiosity row
    (following `merged_into` is the caller's). A record that cannot be read
    is `SOURCE_FAULT` at 0. Pure but for `read_row`."""
    from . import recent_yield

    record: Mapping[str, Any] | None = None
    if kind == KIND_CURIOSITY:
        row = read_row(key)
        record = row if isinstance(row, Mapping) else None
        history = curiosity_history(row, now=now) if isinstance(row, Mapping) else None
    else:
        record = find_goal(goals_state, key)
        history = goal_history(record, now=now) if record is not None else None
    if history is None:
        return {"taste": 0.0, "source": SOURCE_FAULT, "of": key}
    history["engaged"] = engagement(agenda_state, family=family or (
        key if kind == KIND_CURIOSITY else ""), topic_key=topic_key)
    #: BRIEF 712 (2): its part in the taste follows its recent yield.
    got = recent_yield.read_of_row(record)
    return {"taste": round(taste_of_history(history, yield_factor=got["factor"]), 4),
            "source": SOURCE_RECORD, "of": key, "spent": round(spent(history), 4),
            "history": history, "yield": got}


def opinion_reading(nearest: tuple[str, float] | None,
                    opinions: Mapping[str, Any] | None) -> dict[str, Any]:
    """A want with no record: the nearest opinion `(its key, cosine)`, when
    it is at or above `OPINION_BAR` and still held, gives the taste; else
    `none`. Pure."""
    held = opinions if isinstance(opinions, Mapping) else {}
    if nearest is not None:
        key, similarity = nearest
        opinion = held.get(key)
        if isinstance(opinion, Mapping) and float(similarity) >= OPINION_BAR:
            return {"taste": round(opinion_taste(opinion), 4), "source": SOURCE_OPINION,
                    "of": key, "similarity": round(float(similarity), 4),
                    "stance": as_float(opinion.get("stance"))}
        if isinstance(opinion, Mapping):
            return {"taste": 0.0, "source": SOURCE_NONE, "nearest": key,
                    "similarity": round(float(similarity), 4)}
    return {"taste": 0.0, "source": SOURCE_NONE}


def opinions_of(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """`mind.opinions`' held opinions, by key (its `opinions` map). Pure.
    BRIEF 930: a retired opinion (the cull's `caught`) is not held."""
    held = (row or {}).get("opinions") if isinstance(row, Mapping) else None
    return {str(k): v for k, v in held.items()
            if isinstance(v, Mapping) and not v.get("retired")} \
        if isinstance(held, Mapping) else {}


def reading_of(state: Mapping[str, Any] | None, ref: str) -> dict[str, Any] | None:
    """The opinion reading made for the want `ref` at its making, or None."""
    held = (state or {}).get(READINGS_KEY) if isinstance(state, Mapping) else None
    got = held.get(ref) if isinstance(held, Mapping) and ref else None
    return dict(got) if isinstance(got, Mapping) else None


__all__ = [
    "ENGAGED_W", "FINDING_GOAL_PREFIX", "FINDING_KEY_PREFIX", "KIND_CURIOSITY", "KIND_GOAL",
    "OPINION_BAR", "READINGS_KEY", "REINFORCED_W", "SOURCE_FAULT", "SOURCE_NONE",
    "SOURCE_OPINION", "SOURCE_RECORD", "SOURCE_UNMEASURED", "SPENT_SCALE", "UNANSWERED_DROP",
    "STATE", "WRITER", "curiosity_history", "engagement", "find_goal", "goal_history",
    "opinion_reading", "opinion_taste", "opinions_of", "reading_of", "record_of",
    "record_reading", "spent", "taste_of_history",
]
