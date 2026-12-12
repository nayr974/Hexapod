"""The one copy of every primitive the affect engines shared as five to
thirteen copies in RRRobot.

`REWRITE-PLAN.md` 6.4, re-derive: "One `Store` base for state and ledgers, one
`atomic`, one `clamp`, one `quiet_hours`, one `slug`. Today there are five to
thirteen copies of each." This module is that one copy, plus the store shims
the engines share.

Time. Every engine takes `now` as **epoch seconds, a float**, because that is
what the rules' state shapes carry (`mood.json.ts`, `soma.json.updated`,
`taste.json.targets[].last`, `inner_voice.json.last_act_at` are all epochs) and
because a table-driven test's fake clock is then a number. The store's own `ts`
and `updated_at` columns stay the contract's UTC ISO 8601 with milliseconds:
`docs/contracts/store.md`, API. The two are not in conflict -- the row's
timestamps are when the row was written, the payload's are what the engine
believes about the world.

Local time. `local_hour` and `quiet_hours` are wall-clock rules ("07..20 only",
"23..8"), so they need a zone. The default is the brain's `DEFAULT_TZ`
(`brain/context/blocks.py:47`, America/Vancouver), repeated here as a string so
`mind` keeps `dependencies = []` and never imports `brain`.
"""

from __future__ import annotations

import contextlib
import contextvars
import copy
import datetime as _dt
import json
import logging
import math
import re
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import Any, Protocol, runtime_checkable
from zoneinfo import ZoneInfo

log = logging.getLogger("mind")

#: `brain/context/blocks.py:47`. Repeated, not imported: `mind` has no
#: dependencies (mind/pyproject.toml) and the plan's section 4 keeps it a
#: library the brain uses, not a package that uses the brain.
DEFAULT_TZ = "America/Vancouver"

#: Rule 106 (`reachy_common.py:43-60`): the canonical quiet window, and the
#: reason there is exactly one of it -- "some used the wrap-only form (TRUE
#: 24/7 for a same-day window like 1-7 -> silently zeroed the social/restless
#: drives)" (commit `1ebc791` 2026-06-22).
QUIET_START_DEFAULT = 23
QUIET_END_DEFAULT = 8

#: **BRIEF 687: WHOSE ROW IS HIS WORDS, MIND'S HALF.** `brain.row_keys`'
#: `HIS_TURN_SOURCES`, `TURN_SUPERSEDED_BY` and `is_his_words`, respelled
#: because `mind` imports nothing (`mind/pyproject.toml`, `dependencies =
#: []`) -- the `brain/row_keys.py` / `perception/row_keys.py` arrangement: a
#: deliberate duplicate, held equal name for name and row for row by
#: `tests/rules/test_687_a_line_he_talked_past_is_not_in_the_record_twice.py`.
#: `interests.HIS_SOURCES` and `subject.HIS_SOURCES` are this tuple, not
#: copies of it.
HIS_SOURCES: tuple[str, ...] = ("voice", "web")
#: BRIEF 697 B (6), 664's proposal 6: HIS SPOKEN WORDS ARE MACHINE-HEARD. A
#: `voice` turn is the transcriber's words for his, and 10 of the 14 raises
#: he refused in 664 rested on a phrase he did not say or a thing that is not
#: there. Where a minting faculty is shown his words they carry this mark
#: (`heard_mark`), and it is asked to word a want on a phrase it cannot place
#: as a check (`CHECK_PHRASE_LINE`). A typed (`web`) turn carries no mark.
VOICE_SOURCE = "voice"
MACHINE_HEARD = "(machine-heard)"
CHECK_PHRASE_LINE = (
    "His spoken words are marked (machine-heard): the transcriber's words for "
    "his, and they can be wrong. When a goal or a question rests on a phrase of "
    "his you cannot place (a word that makes no sense there, a thing that may "
    "not be there), word it as checking the phrase -- \"did you say ...?\" -- "
    "never as knowing it.")
#: BRIEF 775 (personality.md 2.5, 7.1): ANY MISHEARD WORD IS READ BY WHAT
#: FITS, not only a name. Ryan, decision 342: "make a best assumption that
#: "dusk" is "desk" given the context of the conversation is "desk"". ONE
#: owner sentence, in the robot's first person and with no count in it (613):
#: the sealed prefix carries it whether or not a person is known
#: (`brain.context.prelude`), and the prompts that WRITE from his words carry
#: the same bytes (`exchange_appraisal.SYSTEM`, `followups.messages`,
#: `people.named_messages`), so a slip is not stored as a fact. The stored
#: turn text is never rewritten. BRIEF 779: it also says the other listen's
#: reading may be shown beside his words (`blocks.OTHER_READING_LINE`, in his
#: turn's tail when the two listens differed in words).
MISHEARD_WORD_LINE = (
    "What is said to me is machine-heard and often has a word wrong, usually "
    "one that sounds alike: \"dusk\" for \"desk\". Where my other listen "
    "heard it differently, its reading may be shown beside the words. When a "
    "word does not fit what is being talked about and a word that sounds like "
    "it does, I take "
    "the one that fits and answer that, without remarking on the slip; I ask "
    "only when nothing fits and the answer turns on it.")


def heard_mark(source: object) -> str:
    """697 B (6): the mark for his words from `source`; "" for a typed turn."""
    return MACHINE_HEARD if str(source or "") == VOICE_SOURCE else ""


#: BRIEF 959 (personality.md 2.5, 6): THE REPLY KNOWS A TYPED LINE FROM A
#: HEARD ONE. Live t61700: his typed "Runa", straight after the transcript's
#: "Thanks, Rena.", reached the reply as a bare line, nothing in its context
#: saying one was heard and one typed. HOW HIS LINE CAME is read from
#: `turns.source` (`web` typed, `voice` spoken) and rendered by ONE renderer,
#: `said_head`, for the reply (`brain.context.history`: the region, the tail,
#: the last line, a typed line only) and the subconscious's THE TALK (every
#: line), so the two cannot drift. The mark is fixed when the line is
#: written: `source` never changes, so no earlier line's bytes move.
WEB_SOURCE = "web"
HOW_SPOKEN = "spoken"
HOW_TYPED = "typed"


def how_said(source: object) -> str:
    """959: `typed` for a `web` row, else `spoken`."""
    return HOW_TYPED if str(source or "") == WEB_SOURCE else HOW_SPOKEN


def said_head(who: str, how: str) -> str:
    """959: THE ONE RENDERER of a line's head with how it came, `who (how)`."""
    return f"{who} ({how})" if how else who


def typed_head(who: str, source: object) -> str:
    """959: the reply's head for a line of his: marked only when typed."""
    return said_head(who, HOW_TYPED) if str(source or "") == WEB_SOURCE else who


#: 959 (b): THE ONE STANDING SENTENCE, in the stable prefix (the sealed
#: prelude, beside `MISHEARD_WORD_LINE`) and the subconscious's prompt, never
#: per turn. No word list and no named situation.
TYPED_LINE = (
    f"A line of his marked ({HOW_TYPED}) he typed, and it is exactly what he "
    f"wrote; his other lines were {HOW_SPOKEN}, a transcript of what was heard, "
    "and can be misheard. A line he types straight after a spoken one is often "
    "his correction of how that one was heard.")


#: BRIEF 697 B (2): his name, where a beat of his is shown by name. The
#: brain's `deliver.attribute_turn` says the same of a `role='user'` row.
HIS_NAME = "Ryan"
TURN_ROLE_HIS = "user"
TURN_SUPERSEDED_BY = "superseded_by"


def is_superseded(row: Mapping[str, Any]) -> bool:
    """BRIEF 687: was this `turns` row replaced by a later one (a line he
    talked past, folded by the merge into the next run's row)?"""
    return row.get(TURN_SUPERSEDED_BY) is not None


def is_his_words(row: Mapping[str, Any]) -> bool:
    """BRIEF 687: his role, his channels, and not a line he talked past --
    `brain.row_keys.is_his_words`, the same rule."""
    return (row.get("role") == TURN_ROLE_HIS
            and str(row.get("source") or "") in HIS_SOURCES
            and not is_superseded(row))

#: **THE REFLECTIVE-SOURCE FIREWALL, AND THIS MODULE OWNS IT** (task 183).
#: `docs/architecture/personality.md` section 8's first firewall: "Reflective
#: is not lived." A moment admitted by one of these sources is something the
#: robot THOUGHT, not something that happened in the room, so the nightly
#: pass must not treat it as evidence about the world and today's felt valence
#: must not be stamped by it. Rule 19, `reachy_common.py:32-33`, live since
#: 2026-06-30: "a confabulated regret stamps every moment admitted today".
#:
#: **IT LIVED IN TWO MODULES UNTIL NOW, AND THAT IS WHY IT IS HERE.**
#: `mood.py` and `residents.py` each carried a literal, and a source present
#: in one and absent from the other is a moment that is reflective to the
#: nightly pass and LIVED to the valence -- divergent, silent, and visible
#: only as slightly wrong mood weeks later. Task 181 added the inner life's
#: four to one of them by union and the test written to hold the two equal
#: read the computed one as EMPTY on first writing, which would have passed
#: by construction. `mind/common.py` is the owner because it imports STDLIB
#: ONLY (no cycle is constructible) and both consumers already import from
#: it: `mood.py:36`, `residents.py:43`.
#:
#: The pin is `tests/rules/test_reflective_sources_owner.py`: exactly ONE
#: assignment to the name in the tree AND at least two production modules
#: importing it. Both bounds, because an upper bound alone is satisfied by a
#: constant nobody uses.
INNER_LIFE_SOURCES = frozenset(
    {"inner_life", "inner_life_reflect", "inner_life_remember", "inner_life_goal"}
)

#: The RETIRED proposer path's four, ruled in 2026-10-15 (planning, on gx10-1's
#: find under audit row 8). `loop.apply_self_effects:1564-1578` writes a NOTE as
#: `inner_voice` (or `reflection` on a share-thought carrier, which the seven
#: above already hold), a REFLECT as `reflect`, a REMEMBER as `remember` and a
#: GOAL as `goal` -- four source names this firewall did not hold, so those
#: moments were not flagged reflective and entered the LIVED GROUND, the
#: substrate a faculty cites as a real thing that happened
#: (`preoccupation.py:447`'s non-reflective-beat guard reads it).
#:
#: **THEY DO NOT REACH `day_felt`, and the first telling of this said they
#: did.** One set governs TWO disjoint vocabularies: MOMENT sources, which
#: decide `residents.Moment.reflective`, and NUDGE sources, which decide
#: whether `mood.nudge` stamps the day's felt valence (`mood.py:653-688`,
#: written at `:687` and nowhere else). No path turns a moment into a nudge --
#: all three `mark_moment`/`admit_moment` implementations write a ledger row
#: and return -- and no live `nudge` caller passes any of these four
#: (`music`, `object`, `tick`, `replay` are the four that exist). The harm was
#: real and belonged to the other vocabulary; checked at the writer by both
#: boxes before this landed (results 183 section 6).
#:
#: **BOUNDED TODAY**: the only production caller of `apply_self_effects` is in
#: `mind_propose`, which `superseded_jobs` orphans whenever
#: `BRAIN_SOCIAL_MOMENT=1`. So no new mis-tagged moment can be written while
#: that knob is on; the names are here so that re-arming the proposer cannot
#: quietly reintroduce the gap, which is the opposite order from the one this
#: project usually discovers things in.
PROPOSER_SOURCES = frozenset({"inner_voice", "reflect", "remember", "goal"})

#: BRIEF 457: the subconscious's tag -- its mood episodes, its questions and its
#: `subconscious.thought` rows are what the robot noticed in itself, never
#: lived ground for the nightly pass (design section 9).
SUBCONSCIOUS_SOURCES = frozenset({"subconscious"})

REFLECTIVE_SOURCES = frozenset(
    {"loom", "reverie", "replay", "preoccupation", "belief", "contradiction", "reflection"}
) | INNER_LIFE_SOURCES | PROPOSER_SOURCES | SUBCONSCIOUS_SOURCES


# --------------------------------------------------------------- arithmetic


def clamp(value: float, lo: float, hi: float) -> float:
    """The one clamp."""
    return lo if value < lo else hi if value > hi else value


def ramp(value: float, lo: float, hi: float) -> float:
    """Rule 104 / rule 36: 0 at or below `lo`, 1 at or above `hi`, linear between.

    `drives.py:85-90` and `mood.py:123-125` are the same function; the port
    shares it, as rule 102's port note requires ("share the constants with
    mood").
    """
    if hi <= lo:
        return 0.0 if value < hi else 1.0
    if value <= lo:
        return 0.0
    if value >= hi:
        return 1.0
    return (value - lo) / (hi - lo)


def decay(cur: float, target: float, half_life: float, dt: float) -> float:
    """The shared decay primitive (`reachy_common.py:357-362`, doc preamble).

    `decay(cur, target, hl, dt) = target + (cur - target) * 0.5^(dt/hl)`.
    A non-positive half-life or a non-positive `dt` returns `cur` unchanged:
    the caller has no elapsed time to decay over.
    """
    if half_life <= 0 or dt <= 0:
        return cur
    return target + (cur - target) * math.pow(0.5, dt / half_life)


def half_life_scale(half_life: float, dt: float) -> float:
    """`0.5^(dt/hl)`, the multiplier form (taste rule 110, route rule 126)."""
    if half_life <= 0 or dt <= 0:
        return 1.0
    return math.pow(0.5, dt / half_life)


def search_words(query: object) -> str:
    """BRIEF 621: a web query as two searches are compared: case-folded,
    quotes and punctuation out, whitespace collapsed. The one rule
    (`brain.tools.web.search_key`, `goals.SEARCHED_EMPTY_FIELD`). Pure."""
    return " ".join(re.sub(r"[^\w\s]", " ", str(query or "")).casefold().split())


def pressure(at: float | None, *, now: float, weight: float, half_life: float,
             answered_at: float | None = None,
             answered_half_life: float | None = None) -> float:
    """BRIEF 484: the pressure one act leaves on doing that kind of thing again.

    477's shape (`reach_out.line_pressure`) for any stamp: `weight` at the act,
    halving every `half_life` while it is ignored; from `answered_at` on (he
    took it up), what was left then halves every `answered_half_life`.
    Continuous in `now`; no day boundary, no count. 0.0 with no stamp.
    Decisions 83 and 187: what this replaces was a refusal, and a want that
    out-bids it is let through at any time.
    """
    if at is None:
        return 0.0
    at = float(at)
    if now <= at:
        return float(weight)
    if (answered_at is not None and answered_half_life is not None
            and at <= float(answered_at) < now):
        left = float(weight) * half_life_scale(half_life, float(answered_at) - at)
        return left * half_life_scale(answered_half_life, now - float(answered_at))
    return float(weight) * half_life_scale(half_life, now - at)


def pressure_clears_at(at: float, *, weight: float, half_life: float, want: float,
                       answered_at: float | None = None,
                       answered_half_life: float | None = None) -> float:
    """BRIEF 484: the instant `pressure(at, ...)` first falls to `want` or under.

    Closed form of `pressure`'s two pieces: the ignored decay to the answer
    (if any), then the answered one. `at` when `want >= weight` (it clears at
    once); `inf` when it never can (a non-positive want or half-life).
    """
    at = float(at)
    if want >= weight:
        return at
    if want <= 0.0 or half_life <= 0.0:
        return math.inf
    ignored = at + half_life * math.log2(weight / want)
    if answered_at is None or answered_half_life is None or answered_half_life <= 0.0 \
            or float(answered_at) < at or float(answered_at) >= ignored:
        return ignored
    left = float(weight) * half_life_scale(half_life, float(answered_at) - at)
    return float(answered_at) + answered_half_life * math.log2(left / want)


def stamps_pressure(stamps: Any, *, now: float, weight: float, half_life: float,
                    answered_half_life: float | None = None) -> float:
    """BRIEF 484: the sum of `pressure` over `[{at, answered_at?}, ...]`.

    For a faculty whose acts are a list (a mint, a surfaced sighting) rather
    than one stamp. An unreadable list or entry is no pressure.
    """
    total = 0.0
    for stamp in stamps if isinstance(stamps, list) else ():
        if not isinstance(stamp, Mapping):
            continue
        at, answered = stamp.get("at"), stamp.get("answered_at")
        if not isinstance(at, (int, float)) or isinstance(at, bool):
            continue
        total += pressure(float(at), now=now, weight=weight, half_life=half_life,
                          answered_at=(float(answered) if isinstance(answered, (int, float))
                                       and not isinstance(answered, bool) else None),
                          answered_half_life=answered_half_life)
    return total


def stamps_add(stamps: Any, at: float, *, now: float, weight: float, half_life: float,
               floor: float = 0.05, **extra: Any) -> list[dict[str, Any]]:
    """BRIEF 484: `stamps` with one more act at `at`, dropping any whose part
    of the pressure is under `floor` (so the list stays short by decay, never
    by a count)."""
    kept = [dict(s) for s in (stamps if isinstance(stamps, list) else ())
            if isinstance(s, Mapping) and stamps_pressure(
                [s], now=now, weight=weight, half_life=half_life) >= floor]
    return [*kept, {"at": float(at), **extra}]


# ------------------------------------------------------------------ strings

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def slug(text: object) -> str:
    """Rule 111 / rule 53: lowercase, non-alphanumerics to spaces, trimmed.

    THE THREE LINES ARE THIS FUNCTION AND `_NON_ALNUM` ABOVE IT. The citation
    here used to read `taste.py:80-81`, which named no line in this tree: the
    port put the one `slug` in `mind.common` and `mind.taste` imports it, so
    the pointer sent a reader to whatever happens to sit at those lines of
    `taste.py` (results 300 section 12.5 found it stale; task 306 corrects it
    by symbol, since a line number in either file goes out of date silently).
    `reachy_common.py:414-416` is the pre-port original and stays as history.
    """
    return _NON_ALNUM.sub(" ", str(text or "").lower()).strip()


def truncate(text: object, limit: int) -> str:
    """The `[:n]` the rules write out (nuance 80, gloss 120, intent 60...)."""
    return str(text or "")[:limit]


#: BRIEF 972 (moved here by 974, so the card writer and the day's digest keep
#: text by ONE rule): a writer is ASKED for a size and kept whole to `GUARD`
#: times it; the mark a text cut at a word end carries.
GUARD = 2
CUT_MARK = "…"
#: A sentence's end: its mark, any closing quote or bracket, then a space or
#: the text's end.
_SENTENCE_END = re.compile(r"[.!?][\"'’”)\]]*(?=\s|$)")


def _sentence_cut(text: str, limit: int) -> str:
    """The longest head of `text` that ends a sentence inside `limit`
    characters, "" when none does."""
    ends = [m.end() for m in _SENTENCE_END.finditer(text) if m.end() <= limit]
    return text[:ends[-1]] if ends else ""


def kept_whole(text: object, *, chars: int | None = None, words: int | None = None,
               reached: bool = False) -> tuple[str, bool]:
    """BRIEF 972: a writer's text, its whitespace folded, KEPT WHOLE up to
    `chars` characters or `words` words (the guard); past it, cut at its
    last sentence end inside the guard, or failing one at its last whole
    word with `CUT_MARK`. Never mid-word (a single word longer than the
    guard is the one exception, marked). Returns `(text, cut)`. Pure.

    BRIEF 974: `reached` says the writer was STOPPED at the guard (a
    constrained reply's `maxLength`): the text is then cut even inside it,
    since its last word may be a part of one; a text that so stopped on a
    sentence end is whole and is not cut."""
    flat = " ".join(str(text or "").split())
    if words is not None:
        split = flat.split(" ") if flat else []
        if len(split) <= words:
            return flat, False
        head = " ".join(split[:words])
        return (_sentence_cut(head, len(head))
                or head.rstrip(",;:-–— ") + CUT_MARK), True
    if chars is None or (len(flat) <= chars and not reached):
        return flat, False
    whole = _sentence_cut(flat, chars)
    if whole:
        return whole, whole != flat
    room = chars - len(CUT_MARK)
    head = flat[:room]
    #: The character after the head: unknown (a part word) when the text
    #: stopped inside the room.
    after = flat[room] if len(flat) > room else ""
    if after != " " and " " in head:
        head = head[:head.rfind(" ")]
    return head.rstrip(",;:-–— ") + CUT_MARK, True


#: BRIEF 968's repeat rule, the WORDS half (`brain.mind_loop.subconscious.
#: same_line` adds the speaker): one line is another said again when at least
#: `LINE_SHARE` of EACH line's words are among the other's. It lives here so
#: the mind (970: a taste's repeated line is no new occasion) and the brain
#: read ONE rule; mind does not import brain.
LINE_SHARE = 0.75
_LINE_WORD = re.compile(r"[a-z0-9']+")


def line_words(text: object) -> list[str]:
    """A line's words as the repeat rule reads them. Pure."""
    return _LINE_WORD.findall(str(text or "").lower().replace("’", "'"))


def same_words(a: object, b: object) -> bool:
    """Are lines `a` and `b` the same words (`LINE_SHARE` of each line's
    words among the other's; no substring clause, so a short line is never a
    longer one holding it)? False when either has no words. Pure."""
    one, two = line_words(a), line_words(b)
    if not one or not two:
        return False
    return all(sum(1 for w in x if w in set(y)) / len(x) >= LINE_SHARE
               for x, y in ((one, two), (two, one)))


#: BRIEF 613: the words a prompt spells its figures in, zero to twenty.
SPELLED = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
           "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
           "sixteen", "seventeen", "eighteen", "nineteen", "twenty")


def spelled(n: float) -> str:
    """BRIEF 613: a figure a prompt states, read from the constant the code
    applies and written as the word the prompt already used ("three", not
    "3"), so reading it from the constant leaves the prompt's bytes alone.
    Past twenty, or not a whole number, it is the digits."""
    whole = int(n)
    return SPELLED[whole] if whole == n and 0 <= whole < len(SPELLED) else f"{n:g}"


# --------------------------------------------------------------- local time


def local_dt(now: float, tz: str = DEFAULT_TZ) -> _dt.datetime:
    """`now` (epoch seconds) as an aware local datetime."""
    return _dt.datetime.fromtimestamp(now, ZoneInfo(tz))


def local_hour(now: float, tz: str = DEFAULT_TZ) -> int:
    """The local hour the wall-clock rules are written against."""
    return local_dt(now, tz).hour


def local_hour_float(now: float, tz: str = DEFAULT_TZ) -> float:
    """The local hour as a FRACTION, which is what the night curve reads.

    `local_hour` above truncates to the int the wall-clock window rules want
    (`quiet_hours`'s "23..8"); the circadian curve is continuous and a
    truncated hour would make it a six-step staircase.
    """
    moment = local_dt(now, tz)
    return (
        moment.hour
        + moment.minute / 60.0
        + (moment.second + moment.microsecond / 1_000_000.0) / 3600.0
    )


def local_date(now: float, tz: str = DEFAULT_TZ) -> str:
    """`YYYY-MM-DD` local, the key `day_felt` and the rhythm ledger use."""
    return local_dt(now, tz).strftime("%Y-%m-%d")


def quiet_hours(
    now: float,
    *,
    start: int = QUIET_START_DEFAULT,
    end: int = QUIET_END_DEFAULT,
    tz: str = DEFAULT_TZ,
) -> bool:
    """Rule 106, the canonical `is_quiet`, both window forms.

    Same-day window (`start < end`): quiet iff `start <= h < end`.
    Wrapping window (`start > end`): quiet iff `h >= start or h < end`.
    `start == end`: never quiet.
    """
    hour = local_hour(now, tz)
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


# --------------------------------------------------- the night curve (212)

#: **THE ONE NIGHT CURVE, AND THIS MODULE OWNS IT** (task 212, RYAN-DECISIONS
#: 86, 2026-10-17 00:52Z, verbatim: "I think we should slow them at night").
#:
#: It was `brain/turn/gates.py:204` until 212, read only by the rest scalar's
#: circadian energy. 212 makes the stimulation and connection needs divide
#: their ramps by the SAME curve, and `mind` must not import `brain`
#: (`mind/pyproject.toml` declares `dependencies = []`; `brain` imports `mind`
#: in thirteen files, `mind` imports `brain` in none), so the owner moved HERE
#: and `gates.py` imports it. ONE DEFINITION SITE, asserted by AST
#: (`tests/rules/test_mind_night_curve.py`, the 183 rule): a second assignment
#: in either package is the two-spellings fault, and a curve the rest scalar
#: and the needs disagreed about would be two night curves wearing one name.
#:
#: `(hour, divisor)` anchors on LOCAL hour, linear between, hours past midnight
#: written as 24+ so the list is monotone and spans exactly one day (8.0 to
#: 32.0). 1x through the day, 2x at 23:00, 4x flat from 01:00 to 05:00, back to
#: 1x by 08:00. For the rest scalar it divides tau (at 4x a 60-minute tau is 15
#: minutes); for a need it divides the TIME AXIS of the ramp.
REST_CIRCADIAN_CURVE: tuple[tuple[float, float], ...] = (
    (8.0, 1.0),
    (21.0, 1.0),
    (23.0, 2.0),
    (25.0, 4.0),
    (29.0, 4.0),
    (32.0, 1.0),
)


def circadian_mult(hour: float) -> float:
    """The curve's divisor at local `hour` (fractional, 0 <= hour < 24).

    Piecewise linear over `REST_CIRCADIAN_CURVE`; an hour before the first
    anchor (08:00) is read as the next day's (hour + 24).

    Moved here from `brain/turn/gates.py:639` by task 212, unchanged line for
    line, because the needs and the rest scalar must read one curve and `mind`
    cannot import `brain`. `gates.py` imports this name, so the rest scalar's
    behaviour and `tests/rules/test_rest_circadian.py` are untouched.
    """
    points = REST_CIRCADIAN_CURVE
    h = float(hour) % 24.0
    if h < points[0][0]:
        h += 24.0
    for (h0, m0), (h1, m1) in zip(points, points[1:], strict=False):
        if h0 <= h <= h1:
            return m0 if h1 == h0 else m0 + (m1 - m0) * (h - h0) / (h1 - h0)
    return points[-1][1]


def _circadian_pieces(
    curve: tuple[tuple[float, float], ...] = REST_CIRCADIAN_CURVE,
) -> tuple[tuple[float, float, float, float], ...]:
    """The curve as linear pieces over HOUR-OF-DAY: `(h0, h1, mult_at_h0, k)`.

    `k` is the slope per hour. **DERIVED FROM THE CURVE, never typed out**, so
    a change to an anchor cannot leave a stale second copy -- the same reason
    the curve has one owner at all. Each of the curve's segments is split at
    every multiple of 24 inside it, so the 23:00-to-01:00 segment becomes
    `[23, 24)` at 2.0 rising and `[0, 1)` at 3.0 rising: the pieces then tile
    `[0, 24)` exactly and midnight needs no special case anywhere above.
    """
    out: list[tuple[float, float, float, float]] = []
    for (h0, m0), (h1, m1) in zip(curve, curve[1:], strict=False):
        if h1 <= h0:
            continue
        k = (m1 - m0) / (h1 - h0)
        a = h0
        while a < h1:
            b = min(h1, (math.floor(a / 24.0) + 1) * 24.0)
            end = b % 24.0 or 24.0
            out.append((a % 24.0, end, m0 + k * (a - h0), k))
            a = b
    return tuple(sorted(out))


#: Built once at import: six pieces tiling `[0, 24)` for today's curve.
CIRCADIAN_PIECES = _circadian_pieces()


def _piece_at(hour: float) -> tuple[float, float, float, float]:
    """The piece containing hour-of-day `hour`."""
    h = float(hour) % 24.0
    for piece in CIRCADIAN_PIECES:
        if piece[0] <= h < piece[1]:
            return piece
    #: Unreachable while the pieces tile the day; the last piece is the honest
    #: answer for an `h` that floated onto 24.0 rather than a raise, because a
    #: need must not die on a rounding.
    return CIRCADIAN_PIECES[-1]


def circadian_mult_at(now: float, *, tz: str = DEFAULT_TZ) -> float:
    """The curve's divisor at the local hour of epoch `now`.

    The one converter from epoch to the curve, so no caller spells
    `hour + minute / 60` for itself (`gates.py:838` is the rest scalar's own,
    on a `struct_time` it already holds).
    """
    return circadian_mult(local_hour_float(now, tz))


def circadian_effective_minutes(
    start: float,
    end: float,
    *,
    tz: str = DEFAULT_TZ,
    cap_minutes: float | None = None,
) -> float:
    """`integral from start to end of dt / mult(t)`, in MINUTES, exactly.

    **THE GRADIENT INSIDE THE TIME INTEGRAL, WHICH IS THE WHOLE POINT** (task
    212, RYAN-DECISIONS 86). A need's ramp divides by the curve's multiplier
    *at each instant* between its anchor and now. The arithmetic is closed
    form per piece -- `integral dh / (m0 + k h)` is `ln(...) / k`, and `h / m0`
    where `k` is zero -- accumulated over the pieces the span crosses, so this
    is exact and costs at most six steps a day rather than a fixed-step loop
    on a function called every tick.

    **`elapsed / mult(now)` IS NOT THIS AND IS SPECIFICALLY WRONG -- THOUGH
    NOT FOR THE REASON BRIEF 212 GAVE.** The brief called it a cliff ("at
    22:59 the level is `ramp(299) = 1.0`; at 23:01 it would be
    `ramp(301) / 2.02 = 0.495`, halving the need in two minutes"), and that
    arithmetic does not hold for this curve: `REST_CIRCADIAN_CURVE` rises
    LINEARLY from 1.0 at 21:00 to 2.0 at 23:00, so `circadian_mult` at 22:59
    is already 1.9917 and at 23:01 it is 2.0167. The curve is continuous, so
    the pointwise form is continuous too and there is no two-minute halving
    anywhere in it (measured 2026-10-17, task 212; the first test arm written
    for the brief's figure went red on it).

    **The real fault is worse than a cliff: the pointwise form is
    NON-MONOTONE.** With an anchor at 17:00 and nobody in the room it reads
    1.0000 at 21:00, 0.9259 at 22:00, 0.7778 at 23:00, 0.4815 at midnight and
    0.3333 at 01:00 -- the need SHRINKING by two thirds across eight hours of
    being ignored, because the divisor under the whole elapsed span grows as
    the evening deepens; then it climbs again at dawn. A need that falls while
    it is unmet is not a slower need, it is a different quantity, and a cliff
    at least announces itself at one instant where this is wrong for four
    hours at a stretch. The integral cannot do it: every instant it adds is
    discounted at the rate in force while it was lived and nothing already
    accrued is ever re-rated.
    `tests/rules/test_mind_night_curve.py` drives both readings.

    Correct across midnight and over multi-day gaps by construction: the
    pieces tile `[0, 24)` (`_circadian_pieces`) and the local hour is re-read
    from the zone at every step, so a day boundary and a DST change are both
    just the next step starting in a different piece.

    `cap_minutes` stops the walk once that many effective minutes have
    accrued. It is EXACT for a caller whose ramp saturates there (`ramp(x, lo,
    hi)` is 1.0 for every `x >= hi`), and it bounds the work for an anchor
    days old: 210 effective minutes cannot take more than about a day of wall
    clock even at 4x. Returns 0.0 for an empty or inverted span.
    """
    if not (end > start):
        return 0.0
    cap_hours = None if cap_minutes is None else max(0.0, cap_minutes) / 60.0
    if cap_hours == 0.0:
        return 0.0
    cur = float(start)
    stop = float(end)
    effective_hours = 0.0
    #: The bound is DERIVED, not chosen: at most one step per piece per day
    #: plus a slack of two for the partial pieces at either end. A counted
    #: loop cannot spin on a float that fails to advance.
    limit = int(math.ceil((stop - cur) / 86400.0)) * len(CIRCADIAN_PIECES) + 2
    for _ in range(limit):
        if cur >= stop:
            break
        hour = local_hour_float(cur, tz)
        h0, h1, m_h0, k = _piece_at(hour)
        m_cur = m_h0 + k * (hour - h0)
        if m_cur <= 0.0:  # pragma: no cover - a curve anchor at or below zero
            return 0.0
        step_s = min((h1 - hour) * 3600.0, stop - cur)
        step_h = step_s / 3600.0
        if k == 0.0:
            effective_hours += step_h / m_cur
        else:
            effective_hours += math.log((m_cur + k * step_h) / m_cur) / k
        #: A step of zero is impossible while `hour < h1`, but the local hour
        #: carries microsecond granularity, so the smallest real step is 1 us
        #: and `cur` always moves.
        cur += max(step_s, 1e-6)
        if cap_hours is not None and effective_hours >= cap_hours:
            break
    return effective_hours * 60.0


# ------------------------------------------------------------------- store


@runtime_checkable
class StoreLike(Protocol):
    """The four typed methods of `docs/contracts/store.md`, and nothing else.

    A Protocol rather than an import so `mind` does not depend on `brain`:
    the brain hands its `Store` in, a test hands a fake in, and the socket
    client of the same four calls would work unchanged.
    """

    def get(self, table: str, key: str) -> dict[str, Any] | None: ...

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None: ...

    def append(self, table: str, value: dict, *, writer: str) -> int: ...

    def query(
        self,
        table: str,
        where: dict | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]: ...


class CeilingWarnings:
    """BRIEF 648: a soft ceiling on a read is SAID ONCE A BOOT, not per read.

    `crossed(name, count, ceiling)` is True the first time `count` reaches
    `ceiling` for `name` in this process, and again each time it reaches
    double the count it was last said at; never otherwise. A tripwire that
    fires on every read of a ledger read more than once a second (981 times
    in ten minutes on 11-26) buries the boot's real warnings, and one that
    fires never again cannot show the ledger still growing; a doubling is
    both. A process start is a boot, so the memory is this object's own."""

    def __init__(self) -> None:
        self._said: dict[str, int] = {}
        self._lock = threading.Lock()

    def crossed(self, name: str, count: int, ceiling: int) -> bool:
        if count < ceiling:
            return False
        with self._lock:
            last = self._said.get(name)
            if last is not None and count < 2 * last:
                return False
            self._said[name] = count
            return True

    def reset(self) -> None:
        """A new boot, for a test."""
        with self._lock:
            self._said.clear()


#: `state` keys are dotted names (`docs/contracts/store.md`, Tables). Every row
#: the mind owns lives under `mind.`, so the console and a human reading the
#: table can tell the personality's state from the brain's at a glance.
STATE_PREFIX = "mind."


def state_key(name: str) -> str:
    return name if name.startswith(STATE_PREFIX) else STATE_PREFIX + name


def read_state(store: StoreLike, name: str) -> dict[str, Any] | None:
    """One `state` row's payload, or None. Never raises.

    Failing open is the rule the whole mind is written to: an engine that
    cannot read its own state starts fresh, and an engine that cannot read
    somebody else's proceeds without it. `brain/turn/gates` states the same
    principle for the gates ("going mute on a camera or daemon hiccup is a
    worse failure than answering an empty room").
    """
    try:
        row = store.get("state", state_key(name))
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        #: BRIEF 892: the traceback alone stops at this frame; `stack_info`
        #: names the CALLER (12-08 04:25:31Z's three reads after the store
        #: closed could not say whose they were).
        log.warning("mind: state %s could not be read", name, exc_info=True,
                    stack_info=True)
        return None
    if not row:
        note_read(name, None)
        return None
    payload = row.get("json")
    payload = payload if isinstance(payload, dict) else None
    #: BRIEF 552: inside a guarded run (`run_guarded`) the first read of any
    #: row is its base, whichever helper read it; a no-op outside one.
    note_read(name, payload)
    return payload


def read_via(store: Any, fn: Callable[..., Any], *args: Any, tables: tuple[str, ...],
             sources: tuple[str, ...] | None = None) -> Any:
    """BRIEF 557: `fn(store, *args)`, a raw read (`store.read_sql`) of
    `tables` -- through the brain's read-ahead when `store` is one, so a
    tick's raw read is taken ahead off the loop like its `get` and `query`
    (`brain.store.read_ahead.read_via`, by duck test: the mind imports no
    brain). `sources` scopes a `ledger` read to those sources. `fn` must be
    a module-level function (its name is part of the call's key) returning
    plain values, never a row object."""
    if getattr(store, "TAKES_READS_AHEAD", False) is True:
        if sources is None:
            return store.read(fn, *args, tables=tuple(tables))
        return store.read(fn, *args, tables=tuple(tables), sources=tuple(sources))
    return fn(store, *args)


#: `state.room_now`, PERCEPTION's row. The same constant with the same name is
#: `perception/src/perception/row_keys.py:832` and
#: `brain/src/brain/row_keys.py:1011`. It is REPEATED here and not imported, for
#: the same reason `DEFAULT_TZ` above is repeated: `mind/pyproject.toml` declares
#: `dependencies = []`, so `mind` imports neither `perception` nor `brain`. The
#: name is kept letter-for-letter identical because a SECOND SPELLING of this
#: row's name is the whole defect task 218 found, and
#: `tests/rules/test_mind_room_seam.py` asserts all three constants are one
#: string -- so a drift fails a test instead of going quiet.
ROOM_STATE_KEY = "room_now"


def read_room(store: StoreLike) -> dict[str, Any] | None:
    """`state.room_now` -- perception's row -- or None. Never raises.

    **THE BARE KEY ONLY. IT NEVER TRIES `state.mind.room_now` FIRST.** That is a
    decision, not an omission:

    * Nothing writes the prefixed row. `state.mind.room_now` is absent from the
      live store entirely, while the bare row is written by `perception.room`
      (`perception/room.py:984`) every few seconds. A prefix-first read is a
      dead store round trip on every tick of five faculties, and `mood` and the
      brief pay exactly that today.
    * `STATE_PREFIX` MEANS "a row the mind owns" -- the comment on it says so.
      The room is perception's row, so putting it through `state_key` asserts an
      ownership that is false. Bare is not merely the cheaper read; it is the
      correct one.
    * A fallback would be this defect's own shape again. `read_state` fails
      open, so if a future writer ever did create a mind-owned room row, a
      prefix-first seam would silently REPLACE perception's room for all five
      faculties with no error anywhere -- which is exactly how this stayed
      invisible for as long as it did. No brief asks for a mind-owned room row;
      when one is wanted it should cost one deliberate edit, here, beside this
      comment.
    * The brain already repaired this same defect this way:
      `brain/turn/gates.py:526-531`'s `read_room` reads the bare key only, and
      `brain/social/moment.py:1198-1210` is a second instance routed through it.
      A second reader of one row that behaves differently is the fault family.

    **It takes no key argument, on purpose.** `read_state(store, name)` can be
    called with the wrong name, and that call IS this defect. A seam whose
    signature has nowhere to put a name cannot be called with the wrong one.

    Fails open to None like every read here -- the mind's rule, stated on
    `read_state` above.
    """
    try:
        row = store.get("state", ROOM_STATE_KEY)
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.warning("mind: state %s could not be read", ROOM_STATE_KEY, exc_info=True)
        return None
    if not row:
        return None
    payload = row.get("json")
    return payload if isinstance(payload, dict) else None


def write_state(store: StoreLike, name: str, payload: Mapping[str, Any], *, writer: str) -> bool:
    """Write one `state` row. Returns whether it landed. Never raises."""
    try:
        store.set("state", state_key(name), {"json": dict(payload)}, writer=writer)
    except Exception:  # noqa: BLE001
        log.warning("mind: state %s could not be written", name, exc_info=True)
        return False
    return True


# ------------------------------------- BRIEF 551: a row two processes write

#: BRIEF 551: ONE STATE ROW, TWO PROCESSES, NO LOST UPDATE. A row the brain
#: (a tool's or `asyncio.to_thread`'s worker thread) and a spawned nightly
#: leg (its own `Store.open` connection to the same file) both load whole,
#: change and save whole loses one update when the two interleave; a
#: `threading` lock (542's `interests.LOCK`) cannot see the other process.
#: So a guarded writer's save is a COMPARE-AND-SET at the store
#: (`Store.set_if`): it lands only if the row is still what this writer first
#: read, else nothing is written and the writer re-reads and re-applies.
#:
#: The bookkeeping is per thread, per guarded run (`run_guarded`): the first
#: read of a row in the run is its base (`note_read`; a later re-read by a
#: helper never moves it), and the writer's own landed save becomes the new
#: base, so a run that saves one row twice does not trip on itself. Outside a
#: guarded run nothing is recorded and a save is the plain `write_state`.
#:
#: The bound: `ROW_ATTEMPTS` runs in all, back to back (a conflict means the
#: other writer has already committed, so there is nothing to wait for).
#: Every one moving under it is pathological, and is logged at ERROR with the
#: row's key; the row keeps the other writer's value (never overwritten).
ROW_ATTEMPTS = 4

_GUARD = threading.local()


class RowMoved(Exception):
    """BRIEF 551: a guarded save found its row changed since it was read."""

    def __init__(self, key: str) -> None:
        super().__init__(f"state {key} moved under its writer")
        self.key = key


class RowGaveUp(Exception):
    """BRIEF 552: a `row_writer` found its row moved on every attempt."""

    def __init__(self, key: str) -> None:
        super().__init__(f"state {key} moved under its writer on every attempt")
        self.key = key


def _rows() -> dict[str, Any] | None:
    return getattr(_GUARD, "rows", None)


def guarded() -> bool:
    """Is this thread inside a guarded run (`run_guarded`)?"""
    return _rows() is not None


def note_read(name: str, payload: Mapping[str, Any] | None) -> None:
    """A guarded row's reader records what it read: the FIRST read of the row
    in this run is the base its save must still find. A no-op outside a run."""
    rows = _rows()
    key = state_key(name)
    if rows is not None and key not in rows:
        rows[key] = copy.deepcopy(dict(payload)) if isinstance(payload, Mapping) else None


def base_of(name: str) -> tuple[bool, dict[str, Any] | None]:
    """`(known, payload)`: the base recorded for this row in this run."""
    rows = _rows()
    key = state_key(name)
    if rows is None or key not in rows:
        return False, None
    return True, rows[key]


def rebase(name: str, payload: Mapping[str, Any] | None) -> None:
    """After a conflict merged in: the row as now read is the new base."""
    rows = _rows()
    if rows is not None:
        rows[state_key(name)] = copy.deepcopy(dict(payload)) if isinstance(payload, Mapping) \
            else None


def mark_moved(name: str) -> RowMoved:
    """Say this run must be re-applied (read by `run_guarded` even when the
    writer swallows the exception), and return the exception to raise."""
    if _rows() is not None:
        _GUARD.moved = state_key(name)
    return RowMoved(state_key(name))


def clear_moved() -> None:
    """A writer that re-applied its own change after `RowMoved` (and so must
    NOT be re-run from its read) takes back `mark_moved`'s flag."""
    _GUARD.moved = ""


def cas_state(store: StoreLike, name: str, payload: Mapping[str, Any], *,
              writer: str) -> bool | None:
    """BRIEF 551: write one `state` row only if it is still its base. True:
    landed (and now the base); None: the row moved, nothing written; False:
    the write failed. With no base recorded (outside a guarded run, or no
    read of this row in it) it is `write_state`. Never raises."""
    known, base = base_of(name)
    if not known:
        return write_state(store, name, payload, writer=writer)
    key = state_key(name)
    body = dict(payload)
    expect = None if base is None else {"json": base}
    try:
        set_if = getattr(store, "set_if", None)
        if set_if is not None:
            landed = bool(set_if("state", key, {"json": body}, expect=expect, writer=writer))
        else:
            #: A store double without the method is one process's dicts (and
            #: may hand out the very object it stores, which the writer then
            #: changes in place), so there is nothing to compare: a plain set.
            store.set("state", key, {"json": body}, writer=writer)
            landed = True
    except Exception:  # noqa: BLE001
        log.warning("mind: state %s could not be written", name, exc_info=True)
        return False
    if not landed:
        return None
    #: The base is the row AS STORED (JSON's view: a tuple reads back a list).
    _rows()[key] = json.loads(json.dumps(body))  # type: ignore[index]
    return True


def run_guarded(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """BRIEF 551: run a writer of a guarded row; when a save found the row
    moved, run it again from its first read (re-read, re-apply), at most
    `ROW_ATTEMPTS` times. A writer called inside another's run shares that
    run. Giving up is an ERROR naming the row; a `RowMoved` the writer let
    out is raised again, else its own result (its failure value) returned."""
    if guarded():
        return fn(*args, **kwargs)
    moved, raised, out = "", None, None
    #: BRIEF 552: what `once` recorded lives across the run's attempts.
    _GUARD.once = {}
    for attempt in range(1, ROW_ATTEMPTS + 1):
        _GUARD.rows, _GUARD.moved = {}, ""
        try:
            out, raised = fn(*args, **kwargs), None
        except RowMoved as exc:
            out, raised = None, exc
        finally:
            moved = _GUARD.moved or (raised.key if raised is not None else "")
            _GUARD.rows, _GUARD.moved = None, ""
        if not moved:
            _GUARD.once = None
            return out
        log.info("mind: state %s moved under %s (attempt %d of %d); re-applying",
                 moved, getattr(fn, "__qualname__", fn), attempt, ROW_ATTEMPTS)
    log.error("mind: state %s moved under %s on all %d attempts; gave up, the row keeps "
              "the other writer's value", moved, getattr(fn, "__qualname__", fn), ROW_ATTEMPTS)
    _GUARD.once = None
    if raised is not None:
        raise raised
    return out


def once(key: Any, fn: Callable[[], Any]) -> Any:
    """BRIEF 552: a side effect inside a guarded run, done ONCE: the first
    call runs `fn` and records its result under `key`; a re-run of the
    writer (its row moved) is handed the recorded result and `fn` is not
    called again (a model call is not re-asked, a ledger row not re-written).
    Outside a guarded run it is `fn()`. `key` names the call site (and the
    item, when one site runs per item)."""
    memo = getattr(_GUARD, "once", None)
    if memo is None or not guarded():
        return fn()
    if key not in memo:
        memo[key] = fn()
    return memo[key]


def settle_findings(store: StoreLike, *, writer: str, **named: Any) -> None:
    """BRIEF 943 (c1): a writer that kills a finding (a retracted goal or goal
    finding, a retired or archived question, a forgotten page) tells the
    store, which takes it out of the standing findings' indexes
    (`Store.settle_findings`, migration 0037) and puts back any that stand
    again. `named` is `ids`, `goals`, `keys` or `refs`. A store without it (a
    double) is left alone. Never raises: the kill has landed either way, and
    the reader's own check still drops a withdrawn finding."""
    settle = getattr(store, "settle_findings", None)
    if not callable(settle) or not any(named.values()):
        return
    try:
        settle(writer=writer, **{k: list(v) for k, v in named.items()})
    except Exception:  # noqa: BLE001 - the standing index is the reader's speed
        log.warning("findings: the standing index was not settled", exc_info=True)


# ------------------------------- BRIEF 552: the other rows two processes write


def save_guarded(store: StoreLike, name: str, payload: Mapping[str, Any], *,
                 writer: str) -> bool:
    """BRIEF 552: a guarded row's save. `cas_state`, and a row that moved
    under its writer is raised (`RowMoved`) so `run_guarded` runs the writer
    again from its read. Outside a guarded run it is `write_state`."""
    wrote = cas_state(store, name, payload, writer=writer)
    if wrote is None:
        raise mark_moved(name)
    return wrote


def row_writer(fn: Callable[..., Any]) -> Callable[..., Any]:
    """BRIEF 552: `fn` is one guarded run (`run_guarded`): a writer whose span
    from its first read of a row to its save holds no side effect (no ledger
    row, no model call, no other row's write), so running it again from its
    read repeats nothing. A writer called inside another's run shares it."""
    import functools

    @functools.wraps(fn)
    def held(*args: Any, **kwargs: Any) -> Any:
        #: ITS OWN RUN, EVEN WHEN CALLED INSIDE ANOTHER WRITER'S: a writer
        #: of one row called by a writer of another (a goal's step easing the
        #: mood) re-runs alone when its row moved, never the caller whose
        #: own save has already landed. Its give-up leaves as `RowGaveUp`,
        #: so the caller's run does not read it as the caller's own conflict.
        saved = (getattr(_GUARD, "rows", None), getattr(_GUARD, "moved", ""),
                 getattr(_GUARD, "once", None))
        _GUARD.rows, _GUARD.moved, _GUARD.once = None, "", None
        try:
            return run_guarded(fn, *args, **kwargs)
        except RowMoved as exc:
            raise RowGaveUp(exc.key) from exc
        finally:
            _GUARD.rows, _GUARD.moved, _GUARD.once = saved
    held.__row_writer__ = True  # type: ignore[attr-defined]
    return held


def cas_update(store: StoreLike, name: str,
               ops: Sequence[Callable[[dict[str, Any]], Any]], *, writer: str,
               shape: Callable[[dict[str, Any] | None], dict[str, Any]] | None = None
               ) -> dict[str, Any] | None:
    """BRIEF 552: put a writer's change on the row AS IT IS NOW, never re-running
    the writer. For a writer whose side effects (a model call, ledger rows,
    another row) are already done when it saves: its change is held as `ops`,
    each a function of the row, applied to the row read now (`shape` makes a
    missing or partial row whole) and set only if the row is still what was
    read (`set_if`); a row that moved is read again and the ops applied to
    that, at most `ROW_ATTEMPTS` times. No thread-local state: one read and
    one compare-and-set per attempt, each one synchronous call, so it is safe
    on the event loop between awaits. Returns the row written, or None (the
    give-up is an ERROR naming the key; the row keeps the other writer's
    value). Never raises."""
    key = state_key(name)
    set_if = getattr(store, "set_if", None)
    for attempt in range(1, ROW_ATTEMPTS + 1):
        try:
            got = store.get("state", key)
        except Exception:  # noqa: BLE001
            log.warning("mind: state %s could not be read", name, exc_info=True)
            return None
        now = got.get("json") if isinstance(got, Mapping) else None
        now = now if isinstance(now, dict) else None
        state = copy.deepcopy(now) if now is not None else {}
        if shape is not None:
            state = shape(state if now is not None else None)
        for op in ops:
            op(state)
        body = json.loads(json.dumps(state))
        try:
            if set_if is None:
                store.set("state", key, {"json": body}, writer=writer)
                landed = True
            else:
                expect = None if got is None else {"json": got.get("json")}
                landed = bool(set_if("state", key, {"json": body}, expect=expect,
                                     writer=writer))
        except Exception:  # noqa: BLE001
            log.warning("mind: state %s could not be written", name, exc_info=True)
            return None
        if landed:
            rebase(name, body)
            forget_row("state", key)
            return body
        log.info("mind: state %s moved under its writer (attempt %d of %d); re-applying "
                 "its change", key, attempt, ROW_ATTEMPTS)
    log.error("mind: state %s moved under its writer on all %d attempts; gave up, the row "
              "keeps the other writer's value", key, ROW_ATTEMPTS)
    return None


#: **BRIEF 812: THE COLLECT'S ROW MEMO.** A row the collect reads by its id
#: (`telling`'s ledger and fact rows, `_seen_row` / `_fact_payload` /
#: `_traced_seen`) is read ONCE per collect: what is left of the agenda's
#: collect was 42.5k single-row reads in `add` and 6.3k in `worth` (gx10-1
#: 15:09Z 12-05, read-only: 38,351 ledger reads of 779 rows, 3,700 fact
#: reads of 122), each one waiting on the GIL beside the brain's threads.
#: The memo is one dict in the collect's cache (807's, `agenda.collect`'s
#: `cache["rows"]`), keyed `(table, id)` -> the row (None: no such row), set
#: as this context for the one collect and gone with it, so a row changed
#: between two collects is read changed by the second. NOTHING IS WRITTEN
#: THROUGH IT: a write goes to the store as it always did, and a `state` row
#: a `cas_row` or `cas_update` lands is dropped from it (`forget_row`), with
#: every answer derived from a state row (`DERIVED`), so it is read again.
#: Outside a collect there is no memo and every read is the read it was.
ROW_MEMO_KEY = "rows"
#: The memo's own answers derived from rows (`telling._traced_seen`'s), cleared
#: whenever a state row is dropped.
DERIVED = "derived"
#: The most ids one `IN` read names.
ROW_CHUNK = 500
_ROW_MEMO: contextvars.ContextVar[dict[Any, Any] | None] = contextvars.ContextVar(
    "mind_row_memo", default=None)


def row_memo() -> dict[Any, Any] | None:
    """BRIEF 812: the running collect's row memo, or None outside a collect."""
    return _ROW_MEMO.get()


@contextlib.contextmanager
def row_memo_for(cache: dict[str, Any]) -> Iterator[dict[Any, Any]]:
    """BRIEF 812: the row memo, `cache[ROW_MEMO_KEY]`, for the `with` body."""
    memo = cache.setdefault(ROW_MEMO_KEY, {})
    held = _ROW_MEMO.set(memo)
    try:
        yield memo
    finally:
        _ROW_MEMO.reset(held)


def rows_by_id(store: StoreLike, table: str, ids: Iterable[Any]) -> dict[int, Any]:
    """BRIEF 812: each id's row of `table` (an id that is not an integer, or
    no row, is left out). In a collect an id the memo holds is not read
    again; the rest are read together, one id as the single-row read it
    always was (`where={"id": i}, limit=1`), several in ONE `IN` read on the
    table's integer primary key (`ROW_CHUNK` a read). The rows are the
    store's, shared through the memo: read them, never change them. Raises
    what the store raises."""
    want: dict[int, None] = {}
    for ident in ids:
        try:
            want[int(ident)] = None
        except (TypeError, ValueError):
            continue
    memo = _ROW_MEMO.get()
    out: dict[int, Any] = {}
    miss: list[int] = []
    for ident in want:
        if memo is not None and (table, ident) in memo:
            row = memo[(table, ident)]
            if row is not None:
                out[ident] = row
        else:
            miss.append(ident)
    for start in range(0, len(miss), ROW_CHUNK):
        part = miss[start:start + ROW_CHUNK]
        where: dict[str, Any] = {"id": part[0] if len(part) == 1 else part}
        got: dict[int, Any] = {}
        for row in store.query(table, where=where, limit=len(part)) or ():
            if isinstance(row, Mapping) and row.get("id") is not None:
                got[int(row["id"])] = row
        for ident in part:
            row = got.get(ident)
            if memo is not None:
                memo[(table, ident)] = row
                if row is not None and row.get("key"):
                    memo[(table, "key", str(row["key"]))] = ident
            if row is not None:
                out[ident] = row
    return out


def forget_row(table: str, key: str) -> None:
    """BRIEF 812: a row just written under `key` is not served from the
    running collect's memo afterwards: its entry and every derived answer
    go. Outside a collect it does nothing."""
    memo = _ROW_MEMO.get()
    if memo is None:
        return
    ident = memo.pop((table, "key", str(key)), None)
    if ident is not None:
        memo.pop((table, ident), None)
    memo.pop(DERIVED, None)


def derived_memo() -> dict[Any, Any] | None:
    """BRIEF 812: the running collect's answers derived from rows, or None."""
    memo = _ROW_MEMO.get()
    return None if memo is None else memo.setdefault(DERIVED, {})


def cas_row(store: StoreLike, key: str,
            change: Callable[[dict[str, Any] | None], dict[str, Any] | None], *,
            writer: str) -> dict[str, Any] | None:
    """BRIEF 545: one `state` row under its OWN key (not the mind's prefix:
    a memory tool's `curiosity.<slug>`), read-modify-written as a
    compare-and-set. `change` is handed a copy of the row as it is now (None:
    no such row) and returns the row to write, or None to write nothing; it
    must be a pure function of the row, because a row another writer moved
    in between is read again and `change` applied to that, at most
    `ROW_ATTEMPTS` times. One read and one `set_if` per attempt, no
    thread-local state. Returns the row written, or None (nothing to write,
    a failed read or write, or the give-up, an ERROR naming the key; the row
    keeps the other writer's value). Never raises."""
    set_if = getattr(store, "set_if", None)
    for attempt in range(1, ROW_ATTEMPTS + 1):
        try:
            got = store.get("state", key)
        except Exception:  # noqa: BLE001
            log.warning("mind: state %s could not be read", key, exc_info=True)
            return None
        now = got.get("json") if isinstance(got, Mapping) else None
        now = now if isinstance(now, dict) else None
        body = change(copy.deepcopy(now) if now is not None else None)
        if body is None:
            return None
        body = json.loads(json.dumps(body))
        try:
            if set_if is None:
                store.set("state", key, {"json": body}, writer=writer)
                forget_row("state", key)
                return body
            expect = None if got is None else {"json": got.get("json")}
            if set_if("state", key, {"json": body}, expect=expect, writer=writer):
                #: BRIEF 812: what a collect's memo held of this row is gone.
                forget_row("state", key)
                return body
        except Exception:  # noqa: BLE001
            log.warning("mind: state %s could not be written", key, exc_info=True)
            return None
        log.info("mind: state %s moved under its writer (attempt %d of %d); re-applying "
                 "its change", key, attempt, ROW_ATTEMPTS)
    log.error("mind: state %s moved under its writer on all %d attempts; gave up, the row "
              "keeps the other writer's value", key, ROW_ATTEMPTS)
    return None


def append_ledger(
    store: StoreLike, source: str, payload: Mapping[str, Any], *, writer: str
) -> int | None:
    """One `ledger` row. Returns its id, or None if it did not land.

    `source` is CHECK-constrained in the schema, so a typo is an
    `IntegrityError` at the insert (`docs/contracts/store.md`, ledger.source).
    Migration 0007 is what makes `taste`, `rhythm` and `intent` insertable.
    """
    try:
        return store.append("ledger", {"source": source, "json": dict(payload)}, writer=writer)
    except Exception:  # noqa: BLE001
        log.warning("mind: ledger row (%s) could not be written", source, exc_info=True)
        return None


def iso(now: float) -> str:
    """UTC ISO 8601 with milliseconds, the contract's timestamp format."""
    return (
        _dt.datetime.fromtimestamp(now, _dt.UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def epoch(value: object) -> float | None:
    """An ISO 8601 string or a number as epoch seconds; None if neither.

    The store writes ISO, the rules read epochs, and every reader in this
    package crosses that line exactly here.
    """
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and value:
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = _dt.datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=_dt.UTC)
        return parsed.timestamp()
    return None


def as_float(value: object, default: float = 0.0) -> float:
    try:
        if isinstance(value, bool):
            return default
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def as_int(value: object, default: int = 0) -> int:
    try:
        if isinstance(value, bool):
            return default
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


class NotYet(NotImplementedError):
    """The nightly half of an engine, which task 15 builds.

    Task 14's brief, Part A: "`nightly(store, digest)` left as a stub for task
    15". It is a distinct type so a scheduler wiring it early fails loudly and
    a test can assert the refusal.
    """


def nightly_stub(engine: str, what: str) -> NotYet:
    return NotYet(f"{engine}.nightly is task 15: {what}")
