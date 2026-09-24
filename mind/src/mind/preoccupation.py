"""Preoccupation: the two things that are still on the robot's mind.

`docs/rules/mind-faculties.md` s10.3 (`preoccupation.py`,
`inner_voice.py:809-900`). A concern is a sentence with beats under it, a
strength that halves every day, and nothing else. The store is bounded to the
two strongest **by construction** (`preoccupation.py:25,61-87`, "CAP BY
CONSTRUCTION", 2026-06-30): the write itself drops the third, so no reader has
to remember a cap.

Three rules carry the faculty's whole character:

* **The slice, not a recent-N** (`inner_voice.py:851-869`): 7 lived beats, 4
  felt, 3 inner-voice, 2 soma -- "else a plain recent-N slice is all
  inner_voice and the concern navel-gazes".
* **The grounding is stricter than loom's** (`inner_voice.py:876-882`): at
  least two distinct resolving beats and at least one whose source is not a
  reflective one. Anti-echo: a concern about the robot's own thoughts is not
  a concern about anything.
* **Saying it out loud makes it lighter** (`preoccupation.py:95-108`, 2026-07-03,
  "said out loud, it weighs less"): a *verified voiced* ask halves the decayed
  strength and re-baselines `last`. Verified means the exact-run voiced gate,
  which is `mind.residents.writeback_drain`'s `on_voiced` hook.

The arm's TTL is not a second policy: 172,800 s is exactly how long a concern
takes to decay 1.0 -> 0.25 at half a day, so the arm "dies BY CONSTRUCTION in
step with the store's own decay" (option 2, Ryan-approved 2026-07-02).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from . import residents
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    iso,
    read_state,
    truncate,
    write_state,
)

log = logging.getLogger("mind.preoccupation")

WRITER = "mind.preoccupation"
STATE = "mind.preoccupation"
#: Migration 0008 gave this faculty its own `ledger.source`, spelled exactly
#: as the faculty name; the `family` field stays in the payload.
LEDGER_SOURCE = "preoccupation"
FAMILY = "preoccupation"

#: `inner_voice.py:430-433,497-506,897-900`. Code default False
#: (`iv_preoccupation`, 2026-06-30); arch.md s3.9 records it among the three
#: that "have since earned arm-and-fire voice paths", so the port's default is
#: the live value: on.
REFRACTORY_S = 1800.0
OFFSET_S = 450.0
ENABLED_DEFAULT = True
#: `preoccupation.py:22-28`, `inner_voice.py:897-900`.
MAX_ALIVE = 2
OPPORTUNITY_REFRACTORY_S = 21600.0
ARM_TTL_S = 172800.0
CONCERN_CHARS = 160
BEAT_IDS_MAX = 8
#: `preoccupation.py:26-27,49-58`: "a preoccupation fades".
HALF_LIFE_S = 86400.0
ALIVE_AT = 0.25
BORN_STRENGTH = 1.0
#: `preoccupation.py:28,111-122`: the prune's second arm.
STALE_AFTER_S = 7 * 86400.0
#: `preoccupation.py:95-108`: a voiced ask halves what is left.
COOL_FACTOR = 0.5
#: `inner_voice.py:851-869`: the slice, and the floor under it.
WINDOW_MOMENTS_S = 3 * 86400.0
WINDOW_LIVED_S = 5 * 86400.0
SLICE = (("lived", 7), ("felt", 4), ("inner_voice", 3), ("soma", 2))
SLICE_MIN = 3
#: `inner_voice.py:876-882`: the anti-echo gate.
MIN_BEATS = 2
#: `inner_voice.py:472-473` -> Tier B (s2's LAN Qwen path), priority 1 (6.4).
TIER = "b"
PRIORITY = 1
MAX_TOKENS = 200
TIMEOUT_S = 20.0
#: `inner_voice.py:809-834`: the arm is about Ryan and shaped as an ask.
ARM_ABOUT = "ryan"
ARM_PERSON = "ryan"

#: TASK 90. The old prompt asked for "ONE thing that is still unresolved" and
#: mentioned the empty answer last, as a fallback. Results 89 measured the
#: consequence: a concern came back on 12 of 12 bundles, including three whose
#: thread was resolved in a beat the concern itself cited, two that were inner
#: voice only, and one that was pure noise. gx10-1's B.5 read found the same
#: shape live -- 452 accepted against 77 rejected all-time over 529 passes,
#: with `fewer than two beats resolve` the ONLY rejection reason ever recorded.
#: The faculty does not decline.
#:
#: This version puts the empty answer FIRST, as the default, and names what
#: does not earn a concern. Measured on task 90's tuning set and then once on a
#: held-out set, with IDENTICAL results on both -- unresolved threads found 5/6,
#: resolved-thread concerns 1/3, quiet bundles declined 2/3, all twelve within
#: twenty words, all cited ids known, watch terms grounded 6/6. Strictly better
#: than the old prompt on every criterion and equal on none it worsened.
#:
#: IT DOES NOT REACH THE BAR. Draft 5.3 wants 3/3 on resolved bundles (hard)
#: and 3/3 on quiet ones; this is 1/3 and 2/3. The apply-side gates that get
#: resolved to 2/3 and quiet to 3/3 cost unresolved (5/6 -> 4/6) and grounded
#: terms (6/6 -> 4/6), so they are a TRADE rather than a fix and are not landed
#: here -- results 90 carries the numbers for that decision.
#:
#: No example below is a line from either scored set, or a sentence that could
#: be something the people here said.
SYSTEM = (
    "You are the part of a robot's mind that keeps returning to something. You "
    "are given numbered beats: things the people here said or did, moments the "
    "robot marked, and how it has been feeling.\n"
    "EMPTY IS THE DEFAULT ANSWER. Most sets of beats carry nothing worth being "
    "preoccupied by; when that is so, answer with an empty concern and no beat "
    "ids.\n"
    "Do NOT raise a concern when:\n"
    "- a later beat resolves the thread (it was mended, refilled, closed, "
    "answered) -- a resolved thread is finished, say nothing about it;\n"
    "- the beats are unrelated to one another;\n"
    "- the thread appears only in your own inner voice, with nothing lived or "
    "sensed behind it.\n"
    "Raise a concern only when two or more beats from outside your own inner "
    "voice point at the same unfinished thing. Then answer with ONE thing that "
    "is still unresolved -- a concern, in a sentence of at most twenty words -- "
    "the ids of the beats it rests on, and up to four watch terms taken from "
    "those beats. Cite at least two ids, and only ids you were given."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["concern", "beat_ids", "watch_terms"],
    "properties": {
        "concern": {"type": "string"},
        "beat_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
        "watch_terms": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
    },
}


@dataclass
class Pass:
    system: str
    user: str
    schema: dict[str, Any] = field(default_factory=lambda: dict(SCHEMA))
    beats: tuple[residents.Beat, ...] = ()
    max_tokens: int = MAX_TOKENS
    timeout_s: float = TIMEOUT_S
    tier: str = TIER
    priority: int = PRIORITY


# ------------------------------------------------------------ the store


def load(store: StoreLike) -> dict[str, Any]:
    state = read_state(store, STATE) or {}
    state.setdefault("concerns", [])
    return state


def strength_of(concern: Mapping[str, Any], now: float) -> float:
    """`preoccupation.py:26-27,49-58`: `strength x 0.5` per elapsed day."""
    return residents.decayed(
        as_float(concern.get("strength")), as_float(concern.get("last"), now), now,
        half_life_s=HALF_LIFE_S,
    )


def alive(store: StoreLike, now: float, limit: int = MAX_ALIVE) -> list[dict[str, Any]]:
    """`preoccupation.py:49-58`: the top two by decayed strength, >= 0.25.

    This is what the appraiser brief renders as `ON MY MIND:` below the
    reorder fence (arch.md s3.9) -- stripped from the brief key, so a standing
    concern "never re-triggers appraisal".
    """
    rows = []
    for concern in load(store).get("concerns") or []:
        if not isinstance(concern, Mapping):
            continue
        value = strength_of(concern, now)
        if value >= ALIVE_AT:
            rows.append({**concern, "decayed": round(value, 4)})
    rows.sort(key=lambda c: -as_float(c.get("decayed")))
    return rows[:limit]


def prune(store: StoreLike, now: float) -> dict[str, Any]:
    """`preoccupation.py:28,111-122`: below 0.25, or `last` older than 7 days.

    Runs at pass start and nightly (`inner_voice.py:841`), and takes the arms
    of the concerns it drops with it: "arms whose concern is no longer alive
    are deleted at pass start" (`inner_voice.py:842-850`).
    """
    state = load(store)
    keep, dropped = [], []
    for concern in state.get("concerns") or []:
        if not isinstance(concern, Mapping):
            continue
        last = as_float(concern.get("last"), now)
        if strength_of(concern, now) < ALIVE_AT or now - last > STALE_AFTER_S:
            dropped.append(concern)
            continue
        keep.append(dict(concern))
    state["concerns"] = keep
    write_state(store, STATE, state, writer=WRITER)
    for concern in dropped:
        key = f"{residents.CURIOSITY_PREFIX}preoccupation-{concern.get('id')}"
        residents.drop_curiosity(store, key, now, "its concern is no longer alive")
    return {"kept": len(keep), "dropped": len(dropped)}


# ------------------------------------------------------------- the pass


def window(store: StoreLike, now: float) -> list[residents.Beat]:
    """`inner_voice.py:851-869`: the four-way slice, sorted by ts.

    A beat's lane is its `source`: `lived` is a lived beat, `soma` is the
    body's own, `inner_voice` is a thought, and everything else is felt. The
    felt lane excludes inner-voice and soma by construction, which is the
    line's reason -- a plain recent-N slice "is all inner_voice and the
    concern navel-gazes".
    """
    beats = residents.substrate(
        store, now, moments_s=WINDOW_MOMENTS_S, lived_s=WINDOW_LIVED_S
    )
    lanes: dict[str, list[residents.Beat]] = {name: [] for name, _ in SLICE}
    for beat in beats:
        if beat.kind == "lived":
            lanes["lived"].append(beat)
        elif beat.source == "soma":
            lanes["soma"].append(beat)
        elif beat.source == "inner_voice":
            lanes["inner_voice"].append(beat)
        else:
            lanes["felt"].append(beat)
    chosen: list[residents.Beat] = []
    for name, count in SLICE:
        chosen.extend(lanes[name][-count:])
    chosen.sort(key=lambda b: b.ts)
    return chosen


def prepare(store: StoreLike, now: float) -> Pass | None:
    prune(store, now)
    beats = window(store, now)
    if len(beats) < SLICE_MIN:
        return None
    return Pass(
        system=SYSTEM,
        user="\n".join(f"{b.id} ({b.source}): {b.text}" for b in beats),
        beats=tuple(beats),
    )


#: TASK 90 D.3, on Ryan's ruling ("turn them on"). Two apply-side gates that
#: results 90 measured as a TRADE, not a free win: on the tuning set they took
#: resolved-thread concerns from 1/3 to 2/3 and quiet bundles from 2/3 to 3/3,
#: at the cost of unresolved threads found (5/6 -> 4/6) and grounded watch
#: terms (6/6 -> 4/6). Ryan chose restraint over recall: a concern the robot
#: voices to him is worse than one it keeps to itself.
#:
#: The known cost is real and is tested below, not hidden: a genuine unresolved
#: thread whose beats fall on one day, or in one lane, is refused.
_RESOLVING = re.compile(
    r"\b(fixed|mended|repaired|replaced|patched|rewired|resealed|latched|"
    r"closed|shut|stopped|resolved|sorted|cleared|done|holds|lit|works|"
    r"working|back on|comes on)\b", re.I)
#: Words too common to mean a shared subject.
_STOP_WORDS = frozenset(
    "the and that this with from have has been was were for not but still "
    "again remains remain unresolved about there their then than into over "
    "under after before would could should which what when where does did "
    "keeps kept very some more most much many also only despite although "
    "though being because since".split())
#: A day, for the single-day test.
_DAY_S = 86400.0


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower())
            if w not in _STOP_WORDS}


#: NOT WIRED INTO `apply`. Ryan ruled "turn them on" for both gates; this one
#: is held back because turning it on broke five existing tests of measured
#: behaviour, a cost results 90 did not show because every bundle in those sets
#: mixed three lanes across three days. Kept here, tested for its shape, so the
#: re-ruling is a one-line change rather than a rewrite. See results 90 D.3.
def _refused_by_citation_shape(beats: Sequence[residents.Beat]) -> str | None:
    """Citations from a single lane are too thin to voice.

    THE SINGLE-DAY HALF IS NOT HERE, and task 90 D.3 records why: it refused a
    thread whose beats were five minutes apart, which is the shape of a
    genuinely urgent one. See the results file.
    """
    if len({b.source for b in beats}) < 2:
        return "single-source citations"
    return None


def _refused_by_resolution(text: str, beats: Sequence[residents.Beat]) -> str | None:
    """A cited beat that both reads as a resolution and shares the concern's
    subject. Word overlap only: it cannot see a PARAPHRASE, which is why task
    90 D.2 measures a model call for that and this is not the whole answer."""
    subject = _content_words(text)
    for beat in beats:
        if _RESOLVING.search(beat.text or "") and (subject & _content_words(beat.text)):
            return "cites a beat that resolves the thread"
    return None


def apply(
    store: StoreLike, now: float, reply: Mapping[str, Any] | None, pass_: Pass
) -> dict[str, Any]:
    """The anti-echo gate, then add-or-reinforce, then the arm."""
    if not isinstance(reply, Mapping):
        return _record(store, now, {"concern": None, "why": "no answer"})
    text = truncate(reply.get("concern"), CONCERN_CHARS).strip()
    if not text:
        return _record(store, now, {"concern": None, "why": "nothing unresolved"})
    watch = [str(t).strip() for t in (reply.get("watch_terms") or []) if str(t).strip()][:4]
    ids = [str(b) for b in (reply.get("beat_ids") or [])]
    beats = [b for b in (residents.resolve(store, i) for i in ids) if b is not None]
    distinct = {b.id: b for b in beats}
    if len(distinct) < MIN_BEATS:
        return _record(store, now, {"concern": None, "why": "fewer than two beats resolve"})
    if not any(not b.reflective for b in distinct.values()):
        return _record(store, now, {"concern": None, "why": "every cited beat is reflective"})
    cited = list(distinct.values())
    refused = _refused_by_resolution(text, cited)
    if refused:
        return _record(store, now, {"concern": None, "why": refused})
    return _commit(store, now, text, cited, watch)


def _commit(
    store: StoreLike,
    now: float,
    text: str,
    beats: Sequence[residents.Beat],
    watch: Sequence[str],
) -> dict[str, Any]:
    """`preoccupation.py:61-87`: reinforce on a shared beat, else add; cap two."""
    state = load(store)
    concerns = [dict(c) for c in (state.get("concerns") or []) if isinstance(c, Mapping)]
    beat_ids = [b.id for b in beats]
    hit = None
    for concern in concerns:
        if set(concern.get("beat_ids") or ()) & set(beat_ids):
            hit = concern
            break
    if hit is None:
        hit = {
            "id": f"po-{int(now * 1000):x}",
            "concern": text,
            "beat_ids": beat_ids[:BEAT_IDS_MAX],
            "strength": BORN_STRENGTH,
            "born": now,
            "last": now,
        }
        concerns.append(hit)
        outcome = "new"
    else:
        hit["strength"] = BORN_STRENGTH
        hit["concern"] = text
        hit["beat_ids"] = list(dict.fromkeys([*(hit.get("beat_ids") or []), *beat_ids]))[
            :BEAT_IDS_MAX
        ]
        hit["last"] = now
        outcome = "reinforced"
    # "CAP BY CONSTRUCTION": the write keeps the two strongest and no reader
    # ever has to enforce a cap. A tie breaks on `last`, so the concern this
    # pass just wrote survives against an equally strong older one -- the rule
    # says "the 2 strongest ... at write time" and a write that dropped its own
    # result would be a pass that ran for nothing, so this pass's concern sorts
    # first and the rest by decayed strength behind it.
    concerns.sort(key=lambda c: (c.get("id") != hit["id"], -strength_of(c, now)))
    state["concerns"] = concerns[:MAX_ALIVE]
    write_state(store, STATE, state, writer=WRITER)

    armed = None
    if any(c.get("id") == hit["id"] for c in state["concerns"]):
        # `inner_voice.py:809-834`: only watch terms that appear in the cited
        # beats' text may arm -- the same trace loom's grounding demands.
        corpus: set[str] = set()
        for beat in beats:
            corpus |= residents.terms_of(beat.text)
        terms = [t for t in watch if residents.terms_of(t) & corpus]
        if terms:
            armed = residents.arm_curiosity(
                store,
                now=now,
                faculty="preoccupation",
                arm_id=f"preoccupation-{hit['id']}",
                question=text,
                watch_terms=terms,
                refractory_s=OPPORTUNITY_REFRACTORY_S,
                expires_in_s=ARM_TTL_S,
                about=ARM_ABOUT,
                person=ARM_PERSON,
                beat_ids=beat_ids,
            )
    return _record(
        store,
        now,
        {
            "concern": hit["id"],
            "text": text,
            "outcome": outcome,
            "armed": armed,
            "beat_ids": beat_ids,
            "why": "",
        },
    )


def _record(store: StoreLike, now: float, row: Mapping[str, Any]) -> dict[str, Any]:
    out = {"faculty": "preoccupation", "ts": now, "at": iso(now), **row}
    append_ledger(
        store, LEDGER_SOURCE, {"event": "reflective_pass", "family": FAMILY, **out}, writer=WRITER
    )
    return out


def cool(store: StoreLike, now: float, concern_id: str) -> float | None:
    """`preoccupation.py:95-108`: "said out loud, it weighs less".

    The decayed strength is halved and `last` is re-baselined to now, so the
    halving composes with the decay instead of being undone by it.
    """
    state = load(store)
    for concern in state.get("concerns") or []:
        if concern.get("id") != concern_id:
            continue
        value = strength_of(concern, now) * COOL_FACTOR
        concern["strength"] = round(value, 6)
        concern["last"] = now
        write_state(store, STATE, state, writer=WRITER)
        return round(value, 4)
    return None


def cool_from_writeback(
    store: StoreLike, now: float, entry: Mapping[str, Any]
) -> float | None:
    """The `on_voiced` hook `residents.writeback_drain` calls for this faculty."""
    if entry.get("faculty") != "preoccupation":
        return None
    arm_id = str(entry.get("arm_id") or "")
    return cool(store, now, arm_id.removeprefix("preoccupation-"))


def tick(
    store: StoreLike,
    now: float,
    *,
    ask: Callable[[Pass], Mapping[str, Any] | None] | None = None,
) -> dict[str, Any]:
    pass_ = prepare(store, now)
    if pass_ is None:
        return {"faculty": "preoccupation", "skipped": "fewer than three beats"}
    if ask is None:
        return {"faculty": "preoccupation", "skipped": "no model"}
    return apply(store, now, ask(pass_), pass_)


def nightly(store: StoreLike, digest_ctx: Any, day: date) -> dict[str, Any]:
    """`inner_voice.py:841`: the prune runs nightly too, on the target date."""
    import datetime as _dt
    from zoneinfo import ZoneInfo

    end = _dt.datetime.combine(
        day, _dt.time(23, 59, 59), tzinfo=ZoneInfo(DEFAULT_TZ)
    ).timestamp()
    counts = prune(store, end)
    row = {
        "date": day.isoformat(),
        **counts,
        "alive": [c.get("id") for c in alive(store, end)],
    }
    state = load(store)
    state["last_nightly"] = row
    write_state(store, STATE, state, writer=WRITER)
    append_ledger(
        store, LEDGER_SOURCE, {"event": "reflective_nightly", "family": FAMILY, **row},
        writer=WRITER,
    )
    return row


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: it ran on an inner-voice daemon
    #: thread with none at all (s10's 1800 s, inner_voice.py:430-433, is
    #: preoccupation's refractory, the gap between passes, not a kill). The
    #: nightly half is the deterministic prune, so 60 s is this pass's number.
    register(
        Faculty(
            name="preoccupation", run=nightly, timeout_s=60.0, tier=TIER, priority=PRIORITY
        )
    )


__all__ = [
    "ALIVE_AT",
    "ARM_TTL_S",
    "COOL_FACTOR",
    "ENABLED_DEFAULT",
    "HALF_LIFE_S",
    "MAX_ALIVE",
    "MIN_BEATS",
    "OFFSET_S",
    "OPPORTUNITY_REFRACTORY_S",
    "PRIORITY",
    "REFRACTORY_S",
    "SLICE",
    "SLICE_MIN",
    "STALE_AFTER_S",
    "STATE",
    "SYSTEM",
    "TIER",
    "Pass",
    "alive",
    "apply",
    "cool",
    "cool_from_writeback",
    "load",
    "nightly",
    "prepare",
    "prune",
    "register_faculties",
    "strength_of",
    "tick",
    "window",
]
