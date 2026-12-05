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

from . import curiosity, fragment, hearing, recount, residents
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    iso,
    read_state,
    row_writer,
    save_guarded,
    spelled,
    truncate,
)
from .labels import SEEABLE_WATCH_LINE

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
#: `preoccupation.py:22-28`, `inner_voice.py:897-900`. BRIEF 590: a VIEW, the
#: concerns `alive` shows (the brief's `ON MY MIND:`), the strongest first; no
#: longer what the write keeps. Every concern stays on the row until its own
#: rule lets it go (`prune`: its strength under `ALIVE_AT`, or `last` older
#: than `STALE_AFTER_S`).
MAX_ALIVE = 2
#: BRIEF 484: no longer a window that refuses; `mind.pursuit` reads it as the
#: half-life of the last opportunity's pressure, capped at
#: `pursuit.OPPORTUNITY_HL_MAX_S` (3 h): hours, not a 6 h hold.
OPPORTUNITY_REFRACTORY_S = 21600.0
ARM_TTL_S = 172800.0
CONCERN_CHARS = 160
BEAT_IDS_MAX = 8
#: BRIEF 613: the watch terms a concern keeps, the clip and the prompt's "up to".
WATCH_TERMS_MAX = 4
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
#: 697 B: and the line to him (at most `residents.TO_HIM_WORDS` words).
MAX_TOKENS = 260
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
    "You are the part of a robot's mind that keeps returning to something. "
    #: BRIEF 697 B (2): the beats by who (how it has been feeling among
    #: them), and the concern in its voice.
    + residents.BEATS_ARE + " Among them is how I have been feeling.\n"
    "EMPTY IS THE DEFAULT ANSWER. Most sets of beats carry nothing worth being "
    "preoccupied by; when that is so, answer with an empty concern and no beat "
    "ids.\n"
    "Do NOT raise a concern when:\n"
    "- a later beat resolves the thread (it was mended, refilled, closed, "
    "answered) -- a resolved thread is finished, say nothing about it;\n"
    "- the beats are unrelated to one another;\n"
    "- the thread appears only in your own inner voice, with nothing lived or "
    "sensed behind it.\n"
    #: BRIEF 613: the beats and the watch terms are read from what `apply`
    #: keeps; the concern is clipped to CONCERN_CHARS characters, and "at
    #: most twenty words" was a bound nothing kept.
    f"Raise a concern only when {spelled(MIN_BEATS)} or more beats from outside "
    "your own inner "
    "voice point at the same unfinished thing. Then answer with ONE thing that "
    "is still unresolved -- a concern, in a sentence of at most "
    f"{CONCERN_CHARS} characters -- "
    "the ids of the beats it rests on, and up to "
    f"{spelled(WATCH_TERMS_MAX)} watch terms taken from "
    f"those beats. Cite at least {spelled(MIN_BEATS)} ids, and only ids you were given.\n"
    + residents.THOUGHT_LINE + "\n"
    #: BRIEF 740 (5): in "I", and what it is about, in the same call.
    + residents.REALISE_LINE + "\n"
    #: 697 B, planning's ruling: the line to him, asked separately.
    + residents.TO_HIM_LINE
    #: BRIEF 449 RULING (11): a watch term the camera can see, when it can.
    + SEEABLE_WATCH_LINE
)

#: **THE SENTENCE FIELD, DECLARED BESIDE THE WRITER THAT FILLS IT** (262
#: amendment). The console used to hold its own list of names and read
#: `text` for every domain, which is not a name this module has ever
#: written: his one preoccupation rendered with an empty sentence and
#: `chars` 0 on the live console. Reader and writer share the key as one
#: constant (CLAUDE.md), so the name lives HERE, next to `:480` and the
#: SCHEMA below that require it, and the console imports it.
SENTENCE_FIELD = "concern"

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["concern", residents.ABOUT_FIELD, "beat_ids", "watch_terms",
                 residents.TO_HIM_FIELD],
    "properties": {
        "concern": {"type": "string"},
        #: BRIEF 740 (5): what the concern is about, decided in the same call.
        residents.ABOUT_FIELD: {"type": "string", "enum": list(residents.ABOUTS)},
        #: 697 B, planning's ruling: the line to him, or NONE.
        residents.TO_HIM_FIELD: {"type": "string"},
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
    #: BRIEF 697c (1): the vectors the brain makes at minting (`loom.Pass`'s).
    lines: Mapping[str, Sequence[float]] | None = None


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


@row_writer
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
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    for concern in dropped:
        key = f"{residents.CURIOSITY_PREFIX}preoccupation-{concern.get('id')}"
        residents.drop_curiosity(store, key, now, "its concern is no longer alive")
    return {"kept": len(keep), "dropped": len(dropped)}


# ------------------------------------------------------------- the pass


def window(store: StoreLike, now: float, *, session_id: str = "",
           his_sources: Sequence[str] = ()) -> list[residents.Beat]:
    """`inner_voice.py:851-869`: the four-way slice, sorted by ts.

    A beat's lane is its `source`: `lived` is a lived beat, `soma` is the
    body's own, `inner_voice` is a thought, and everything else is felt. The
    felt lane excludes inner-voice and soma by construction, which is the
    line's reason -- a plain recent-N slice "is all inner_voice and the
    concern navel-gazes".
    """
    beats = residents.substrate(
        store, now, moments_s=WINDOW_MOMENTS_S, lived_s=WINDOW_LIVED_S,
        session_id=session_id, his_sources=his_sources,
    )
    lanes: dict[str, list[residents.Beat]] = {name: [] for name, _ in SLICE}
    for beat in beats:
        #: BRIEF 443: his turn is a thing the people here said -- the lane
        #: this slice was built for and no writer ever filled.
        if beat.kind in ("lived", residents.TURN_KIND):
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


def prepare(store: StoreLike, now: float, *, session_id: str = "",
            his_sources: Sequence[str] = ()) -> Pass | None:
    prune(store, now)
    beats = window(store, now, session_id=session_id, his_sources=his_sources)
    if len(beats) < SLICE_MIN:
        return None
    return Pass(
        system=SYSTEM,
        #: BRIEF 697 B (2): by who, not by source name.
        user=residents.render_beats(beats),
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


#: TASK 90 D.6 (2026-09-24): the SECOND read, for the paraphrase the regex
#: above cannot see.
#:
#: `_refused_by_resolution` is word overlap, so it misses a beat that settles
#: the thread in different words. Task 90 D.5 measured the cost: across three
#: paraphrasings of the held-out set the landed prompt read 3/3 on resolved
#: bundles under ONE wording and 2/3 under the other two -- **1 of 3 wordings**
#: -- and every failure was the same bundle, twice, in two opposite ways. Once
#: the model narrated the resolution itself as though it were a live worry
#: ("the tyre patch held firm"); once it flatly contradicted the resolution
#: ("pressure remains unstable despite the patch"). One is a gate missing a
#: benign restatement, the other a comprehension miss, and no single regex
#: catches both.
#:
#: D.6 measured this check against all four sets, once each at temperature 0:
#: held-out, v1, v2, v3 all read **3/3**, the check fired on exactly the three
#: resolved bundles in three of the four runs, and it called **no unresolved
#: bundle resolved** in any run. That last number is the one that matters --
#: a check that buys clean resolved bundles by silencing genuine concerns
#: would be worse than the miss it fixes.
#:
#: IT IS OFF UNLESS A CALLER PASSES IT. `apply` and `tick` take `recheck=None`
#: and behave exactly as before without it; the model call belongs to the
#: caller, the same way `ask` does, because this module does no I/O.
RESOLVED_CHECK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["resolved", "by_beat_id"],
    "properties": {
        "resolved": {"type": "boolean"},
        "by_beat_id": {"type": "string"},
    },
}
RESOLVED_CHECK_SYSTEM = (
    "You are given a concern a machine is about to voice, and the most recent "
    "things it noticed. Answer whether one of those beats ALREADY RESOLVED the "
    "thing the concern is about -- it was mended, replaced, closed, refilled, "
    "answered or otherwise finished. Answer true only when a beat plainly "
    "settles it, and name that beat's id. If nothing settles it, answer false "
    "with an empty id. A beat that merely mentions the same subject does not "
    "resolve it."
)
RESOLVED_CHECK_MAX_TOKENS = 40
RESOLVED_CHECK_TIMEOUT_S = 10.0
#: The three most recent cited beats. D.6 measured this width; a wider window
#: was not tried and is not implied.
RESOLVED_CHECK_BEATS = 3
RESOLVED_CHECK_CONSUMER = "mind.preoccupation.resolved_check"


def resolution_check_user(text: str, beats: Sequence[residents.Beat]) -> str:
    """The user half of the second call, so every caller sends the same one."""
    recent = list(beats)[-RESOLVED_CHECK_BEATS:]
    return ("CONCERN: " + text + "\nRECENT BEATS:\n"
            + "\n".join(f"{b.id}: {b.text}" for b in recent))


def _refused_by_recheck(
    text: str,
    beats: Sequence[residents.Beat],
    recheck: Callable[[str, tuple[residents.Beat, ...]], bool | None] | None,
) -> str | None:
    """Ask the caller's second read whether a cited beat already settled this.

    FAILS CLOSED, on the planning ruling of 2026-09-24: a check that raises,
    times out or comes back with no answer DROPS the concern for that pass,
    with `why="check failed"` of its own.

    This reverses what D.6 first landed. The bench returned "not resolved" on
    any exception, so fail-open was what D.6 measured, and that is what went in
    -- with the conflict written down rather than settled quietly. The conflict
    was with D.3, where Ryan chose restraint over recall ("a concern the robot
    voices to him is worse than one it keeps to itself"), and the bar's 4.4.
    Planning ruled for restraint: a wrongly voiced concern outranks a missed
    one, so a check we could not run is a reason to stay quiet, not to speak.

    "check failed" is its OWN reason and not folded into the resolved one, so
    a broken second read is COUNTED in the `reflective_pass` ledger rows rather
    than hiding inside "a second read finds the thread resolved". A faculty
    that goes quiet because its check is broken must be visibly quiet.

    A `None` answer is treated as a failure, not as "not resolved". The
    callable is typed `bool | None`; `False` is an answer and passes the
    concern through, `None` is the absence of one and does not. That goes
    slightly beyond the words of the ruling, which named raising and timing
    out, and it is written here so it can be overruled deliberately.
    """
    if recheck is None:
        return None
    try:
        resolved = recheck(text, tuple(beats))
    except Exception:  # noqa: BLE001 - see the docstring: this drops the concern
        log.warning("resolved_check raised; concern dropped for this pass", exc_info=True)
        return "check failed"
    if resolved is None:
        log.warning("resolved_check gave no answer; concern dropped for this pass")
        return "check failed"
    if resolved:
        return "a second read finds the thread resolved"
    return None


def apply(
    store: StoreLike,
    now: float,
    reply: Mapping[str, Any] | None,
    pass_: Pass,
    *,
    recheck: Callable[[str, tuple[residents.Beat, ...]], bool | None] | None = None,
) -> dict[str, Any]:
    """The anti-echo gate, then add-or-reinforce, then the arm."""
    if not isinstance(reply, Mapping):
        return _record(store, now, {"concern": None, "why": "no answer"})
    text = truncate(reply.get("concern"), CONCERN_CHARS).strip()
    if not text:
        return _record(store, now, {"concern": None, "why": "nothing unresolved"})
    watch = [str(t).strip() for t in (reply.get("watch_terms") or [])
             if str(t).strip()][:WATCH_TERMS_MAX]
    ids = [str(b) for b in (reply.get("beat_ids") or [])]
    beats = [b for b in (residents.resolve(store, i) for i in ids) if b is not None]
    distinct = {b.id: b for b in beats}
    if len(distinct) < MIN_BEATS:
        return _record(store, now, {"concern": None, "why": "fewer than two beats resolve"})
    cited = list(distinct.values())
    if not any(not b.reflective for b in distinct.values()):
        residents.record_refused(store, now=now, faculty="preoccupation",
                                 reason="every cited beat is reflective", beats=cited,
                                 writer=WRITER)
        return _record(store, now, {"concern": None, "why": "every cited beat is reflective"})
    #: BRIEF 443: and `rest` -- the doze -- is the inner life's own too; 438's
    #: #16 rested on four `rest` beats and nothing else.
    if not residents.outside_ground(cited):
        residents.record_refused(store, now=now, faculty="preoccupation",
                                 reason=residents.WHY_INNER_LIFE_ONLY, beats=cited,
                                 writer=WRITER)
        return _record(store, now, {"concern": None, "why": residents.WHY_INNER_LIFE_ONLY})
    #: BRIEF 803: a cited turn of his that was cut off arms no concern.
    cut = fragment.refused_on(store, site=fragment.SITE_PREOCCUPATION,
                              refs=[b.id for b in cited], now=now, writer=WRITER)
    if cut is not None:
        residents.record_refused(store, now=now, faculty="preoccupation",
                                 reason=residents.WHY_FRAGMENT, beats=cited, writer=WRITER)
        return _record(store, now, {"concern": None, "why": residents.WHY_FRAGMENT})
    #: BRIEF 825: a concern that is a doubt about what was heard, or that
    #: rests on overheard turns alone, arms nothing.
    heard = hearing.refused_on(store, site=fragment.SITE_PREOCCUPATION,
                               text=[text, str(reply.get(residents.TO_HIM_FIELD) or "")],
                               refs=[[b.id for b in cited], text,
                                     str(reply.get(residents.TO_HIM_FIELD) or "")],
                               now=now, writer=WRITER)
    if heard is not None:
        why = residents.WHY_HEARING[heard[0]]
        residents.record_refused(store, now=now, faculty="preoccupation",
                                 reason=why, beats=cited, writer=WRITER)
        return _record(store, now, {"concern": None, "why": why})
    refused = _refused_by_resolution(text, cited)
    if refused:
        return _record(store, now, {"concern": None, "why": refused})
    #: Deterministic first, model second: the cheap gate settles what it can,
    #: and the call is only made for what survives it (as D.6 measured).
    refused = _refused_by_recheck(text, cited, recheck)
    if refused:
        return _record(store, now, {"concern": None, "why": refused})
    #: 697 B, planning's ruling: the concern is the thought and is kept as
    #: always; only the line to him may arm (`_commit`).
    #: **BRIEF 740 (5): A CONCERN ABOUT ITS MACHINERY IS NOT A CONCERN**: kept
    #: as this pass's row, never in the concerns, never armed, never a line to
    #: him (decision 331, answer 4). Planning's added case: the orange item,
    #: a preoccupation over a word it misheard ("Did you say 'Orion' or just
    #: static?"), is its own hearing and lands here.
    about = residents.about_of(reply)
    if residents.about_machinery(reply):
        return _record(store, now, {"concern": None, "why": residents.WHY_MACHINERY,
                                    "thought": text, residents.ABOUT_FIELD: about or
                                    residents.ABOUT_MACHINERY, "beat_ids": [b.id for b in cited]})
    #: BRIEF 740 (2): its own first person is said, never its own error.
    line, not_said = residents.to_him_line(reply.get(residents.TO_HIM_FIELD),
                                           origin="preoccupation")
    #: BRIEF 715 (a): a recount rests on a live turn among the cited beats.
    line, rests, why = recount.gate_line(
        store, line, shown=recount.shown_turn_ids(b.id for b in cited))
    not_said = why or not_said
    return _commit(store, now, text, cited, watch, to_him=line, not_said=not_said,
                   lines=getattr(pass_, "lines", None), rests=rests)


@row_writer
def _commit(
    store: StoreLike,
    now: float,
    text: str,
    beats: Sequence[residents.Beat],
    watch: Sequence[str],
    *,
    to_him: str = "",
    not_said: str = "",
    lines: Mapping[str, Sequence[float]] | None = None,
    rests: Sequence[int] = (),
) -> dict[str, Any]:
    """`preoccupation.py:61-87`: reinforce on a shared beat, else add. BRIEF
    590: no count cuts the concerns (it kept the two strongest). 697 B: the
    arm is asked by `to_him` alone; with none the concern is kept, unarmed."""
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
    #: BRIEF 590: NOTHING IS CUT HERE BY COUNT (decisions 83 and 187). Until
    #: 590 the write kept the two strongest ("cap by construction"), so a third
    #: concern the robot still cared about was deleted the moment a newer one
    #: arrived, while its arm stayed armed with no concern behind it. Every
    #: concern now stays until `prune` lets it go by its own fade or staleness;
    #: `alive` shows the strongest as the view. This pass's concern first and
    #: the rest by decayed strength, the order the row always had.
    concerns.sort(key=lambda c: (c.get("id") != hit["id"], -strength_of(c, now)))
    state["concerns"] = concerns
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552

    armed = None
    rearmed = None
    repeat = None
    if to_him and any(c.get("id") == hit["id"] for c in state["concerns"]):
        # `inner_voice.py:809-834`: only watch terms that appear in the cited
        # beats' text may arm -- the same trace loom's grounding demands.
        corpus: set[str] = set()
        for beat in beats:
            corpus |= residents.terms_of(beat.text)
        terms = [t for t in watch if residents.terms_of(t) & corpus]
        arm_id = f"preoccupation-{hit['id']}"
        #: BRIEF 443 (2): a near-duplicate of another OPEN row re-arms that row
        #: (this concern's own arm is the same question and re-arms by key).
        near = curiosity.near_open(store, text, now=now,
                                   exclude=(f"{residents.CURIOSITY_PREFIX}{arm_id}",)
                                   ) if terms else None
        #: BRIEF 697c (1): a line to him near in meaning to ANOTHER open
        #: item's line reinforces that item and mints nothing.
        repeat = curiosity.repeat_of(store, to_him, lines, now=now,
                                     exclude=(f"{residents.CURIOSITY_PREFIX}{arm_id}",)
                                     ) if terms and near is None else None
        if near is not None and curiosity.rearm(store, near[0], now=now,
                                                origin="preoccupation", writer=WRITER,
                                                score=near[1]):
            rearmed = near[0]
        elif repeat is not None and curiosity.rearm(store, repeat[0], now=now,
                                                    origin="preoccupation", writer=WRITER,
                                                    score=repeat[1]):
            rearmed = repeat[0]
        elif terms:
            armed = residents.arm_curiosity(
                store,
                now=now,
                faculty="preoccupation",
                #: 295: this faculty's arm kind, from the one vocabulary.
                kind=residents.KIND_PREOCCUPATION,
                arm_id=arm_id,
                #: 697 B: asked by the line to him; the concern beside it.
                question=to_him,
                thought=text,
                watch_terms=terms,
                refractory_s=OPPORTUNITY_REFRACTORY_S,
                expires_in_s=ARM_TTL_S,
                about=ARM_ABOUT,
                person=ARM_PERSON,
                beat_ids=beat_ids,
            )
            #: BRIEF 715 (iii): the arm carries the turns its line rests on,
            #: as loom's and the WONDER's do.
            recount.stamp_rests_on(store, armed, rests)
    return _record(
        store,
        now,
        {
            "concern": hit["id"],
            "text": text,
            "outcome": outcome,
            "armed": armed,
            **({"rearmed": rearmed} if rearmed else {}),
            **({"repeat_of": repeat[0], "joined": repeat[2], "cosine": round(repeat[1], 4)}
               if repeat is not None and rearmed == repeat[0] else {}),
            residents.TO_HIM_FIELD: to_him,
            "beat_ids": beat_ids,
            recount.RESTS_ON_FIELD: [f"t{int(i)}" for i in rests],
            "why": (curiosity.WHY_REPEAT if repeat is not None and rearmed == repeat[0]
                    else "" if to_him else not_said),
        },
    )


def _record(store: StoreLike, now: float, row: Mapping[str, Any]) -> dict[str, Any]:
    out = {"faculty": "preoccupation", "ts": now, "at": iso(now), **row}
    append_ledger(
        store, LEDGER_SOURCE, {"event": "reflective_pass", "family": FAMILY, **out}, writer=WRITER
    )
    return out


@row_writer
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
        save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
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
    recheck: Callable[[str, tuple[residents.Beat, ...]], bool | None] | None = None,
) -> dict[str, Any]:
    pass_ = prepare(store, now)
    if pass_ is None:
        return {"faculty": "preoccupation", "skipped": "fewer than three beats"}
    if ask is None:
        return {"faculty": "preoccupation", "skipped": "no model"}
    return apply(store, now, ask(pass_), pass_, recheck=recheck)


@row_writer
def _stamp_nightly(store: StoreLike, row: Mapping[str, Any]) -> None:
    """The night's prune on the row (BRIEF 552: one guarded write)."""
    state = load(store)
    state["last_nightly"] = dict(row)
    save_guarded(store, STATE, state, writer=WRITER)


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
    _stamp_nightly(store, row)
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
