"""The ``## Self (live)`` block, composed once per turn from `state` rows.

Task 14 Part B. `docs/rules/mind-inner-voice.md` section 6 is the whole
specification: fourteen numbered line kinds in a fixed order, each with the
condition it is emitted under, the row it is read from, and its caps. Section
6's own header row names the module this file replaces -- RRRobot's
`context/self_block.py:compose`, "in-process, called by `context/builder.py`
on every turn" -- and drops the second, contract-mirrored copy the workspace
hook kept ("the contract-mirrored duplicate disappears", plan 6.4).

**What changed in task 14.** Task 11 shipped the order as a list of thirteen
placeholder `self.*` keys that nothing wrote. Part A gives five of those lines
a real writer, so this module reads the mind's own rows first and falls back to
the placeholder key:

| §6 | line | first source | fallback |
|---|---|---|---|
| 1 | the mood line | `mind.mood.mood_line` | `self.mood` |
| 2 | `Stance:` | `mind.mood.stance.line` | `self.stance` |
| 3 | `Needs:` | `mind.route.need_bands` (Part C writes it) | `self.needs` |
| 4 | `Body:` | `mind.soma.vitals[*].line` | `self.soma` |
| 5 | `Rest:` | `state.rest` (`brain.turn.gates`, its sole writer) | -- |
| 6 | `Overheard nearby ...` | `self.overheard` | -- |
| 7 | the taste line | `mind.taste.line` | `self.taste` |
| 8 | the concept line | `mind.taste.concept_line` | `self.concept` |
| 9 | `Lately:` | `self.lately` | -- |
| 10 | `Realign:` | `self.realign` | -- |
| 11 | the goal line | `self.goal` | -- |
| 13 | `Holding an intent:` | `mind.route_intents_durable.intents` | `self.intent` |
| 14 | `With you:` | `self.with_you` | -- |
| -- | the integration status lines | `state.integration.*` | -- |

§6 line 12 (the question on your mind) has no source in this slice: it reads
`curiosities.json`, which is task 15, and it shares line 11's reach-out gate.
It is left out rather than faked, and it takes line 11's slot when it arrives.

**No import edge onto `mind`.** `brain` does not depend on `mind`
(`brain/pyproject.toml`), and this module does not import it: it reads the
decoded `json` of `state` rows as plain mappings, which is what
`LiveBlockSource` hands it. The one number shared with the engines,
`SOMA_FRESH_S` 1,500 s, is already carried in `blocks.py` from
`docs/rules/brain-core.md` section 8 and equals `mind.soma.SOMA_STALE_S`.

**Degradation.** Every line is conditional. A key that is missing, empty, or
whose freshness rule fails contributes nothing -- "an absent line is the rule,
not a placeholder" -- so with no `mind.*` rows in the store at all the block is
exactly what task 11 and task 12 produced from the same placeholder rows, and
with no rows at all it is the empty string. That is tested
(`tests/rules/test_self_block.py`).

The block is sized by `blocks.render_self`, which caps it at
``SELF_BUDGET_TOKENS`` inside the 500-token volatile tail by dropping whole
lines from the end of this order (D13: "budgeted, not carried whole").
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from zoneinfo import ZoneInfo

from ..row_keys import MOOD_STATE_KEY
from .blocks import (
    DEFAULT_TZ,
    INTEGRATION_LINES,
    INTEGRATION_PREFIX,
    REALIGN_MAX_DAYS,
    SOMA_FRESH_S,
    _text,
    as_epoch,
)

_LOG = logging.getLogger(__name__)

# -- the rows this block reads ---------------------------------------------
#: Part A's mapping table (`docs/results/14-mind-slice-1.md`): one `state` row
#: per engine, all under `mind.`. Named here rather than imported so the
#: context package keeps no dependency on the `mind` package.
#:
#: TASK 43 PART B.4: the string itself now comes from `brain/row_keys.py`,
#: which is this repo's one place for a key a reader and a writer share -- the
#: converge push read a `mood` row that has never existed while this one was
#: right all along, and two right strings and one wrong one is exactly the
#: shape that fault takes. The alias keeps this module's own name.
MOOD_KEY = MOOD_STATE_KEY
SOMA_KEY = "mind.soma"
TASTE_KEY = "mind.taste"
DURABLE_INTENT_KEY = "mind.route_intents_durable"
REST_KEY = "rest"

#: §6 line 3's source is `inner_voice.json.need_bands`. The lane election that
#: writes it is task 14 Part C's -- section 1.2, "Need lane / bands / routed
#: ... every spin, above the presence gate ... for `proactive-tick` and the
#: self block" -- and Part C gives it a row of its own,
#: `state.mind.need_lane`, whose band field is `bands`
#: (`brain/mind_loop/residents.py:394-408`, one entry per lane, `high` /
#: `moderate` / `low` with the 0.7-on 0.65-off hysteresis). `mind.route`, where
#: Part A's mapping table puts the rest of `inner_voice.json`, is read after it
#: under the rules document's own field name, so the line does not depend on
#: which of the two rows the value ends up in. Until one of them exists the
#: line is simply absent.
NEED_KEYS: tuple[str, ...] = ("mind.need_lane", "mind.route")
#: `bands` is Part C's field name, `need_bands` the rules document's.
NEED_BAND_FIELDS: tuple[str, ...] = ("bands", "need_bands")

#: `mind/vitals.py:41`, which is rule 72's order and §6 line 4's: "order sight,
#: room-sense, mind, memory-pressure, disk".
VITALS: tuple[str, ...] = ("sight", "room-sense", "mind", "memory-pressure", "disk")

#: `mind/drives.py:75` (`LANE_OF_DRIVE`): social -> connection, restless ->
#: stimulation, competence -> growth. The order the lanes are named in, so
#: "the first moderate" is a defined line and not a dict-order accident.
LANES: tuple[str, ...] = ("connection", "stimulation", "growth")

# -- per-line caps and windows ---------------------------------------------
#: §6 line 5: "`rest.json` enabled and fresh <= 90 s". The same 90 s is the
#: groggy window after `woke_from_rest_at` (`brain/turn/gates.py:601-602`,
#: "the 90 s groggy window after a wake-from-rest").
REST_FRESH_S = 90.0
GROGGY_S = 90.0
#: §6 line 5's middle band: "heavy-lidded (depth >= 0.5)".
REST_HEAVY_DEPTH = 0.5

#: §6 line 6: entries <= 90 s, "last 3 x 60 chars".
OVERHEARD_FRESH_S = 90.0
OVERHEARD_MAX = 3
OVERHEARD_CHARS = 60

#: §6 line 13: `<what[:90]>`.
INTENT_CHARS = 90

#: Rule 106 (`mind-affect.md`), the canonical wrap-aware quiet hours, default
#: 23..08 -- the same window `brain/turn/gates.py:174-175` carries. §6 line 13
#: is gated "not quiet"; the knobs that can move the bounds are Part C's, so
#: the default is used here and the line is withheld inside it.
QUIET_START, QUIET_END = 23, 8

#: §6 line 4's tail, verbatim.
BODY_SUFFIX = " — worth mentioning if it feels honest to."
#: §6 line 6's prefix, verbatim.
OVERHEARD_PREFIX = "Overheard nearby (not addressed to you):"
#: §6 line 13's tail, verbatim.
INTENT_SUFFIX = " — gently follow up if the moment fits."
#: The separator §6 writes between two items on one line (lines 3, 6, 14).
JOIN = " · "


@dataclasses.dataclass(frozen=True)
class Ctx:
    """One turn's inputs. `state` is `state key -> decoded json`."""

    state: Mapping[str, Any]
    now: float
    soma_enabled: bool = True
    tz: str = DEFAULT_TZ

    def row(self, key: str) -> Mapping[str, Any] | None:
        """The row at `key` when it is an object, else None."""
        value = self.state.get(key)
        return value if isinstance(value, Mapping) else None

    def raw(self, key: str) -> Any:
        return self.state.get(key)


@dataclasses.dataclass(frozen=True)
class LineSpec:
    """One line kind: what it is called, which §6 row it is, what it reads."""

    name: str
    section: str
    keys: tuple[str, ...]
    render: Callable[[Ctx], str]


# -- the lines, in §6's order ----------------------------------------------
def _mood(ctx: Ctx) -> str:
    """§6 line 1: the mood line, bare (it carries its own "Mood:" prefix).

    `mind.mood.mood_line` is rule 70's line, written by `mind.mood.tick`
    ("Mood: content, energy moderate — ..."). No freshness rule: §6 gives
    lines 1 and 2 none, and a mood that has not been re-derived for an hour is
    still the mood the robot was last in.
    """
    row = ctx.row(MOOD_KEY)
    if row is not None:
        line = _text(row.get("mood_line"))
        if line:
            return line
    return _text(ctx.raw("self.mood"))


def _stance(ctx: Ctx) -> str:
    """§6 line 2: `Stance: <line>`, "non-empty".

    Rule 64: the stance line is imperative and comes off the vector's bands
    (`mind.mood.stance.line`).
    """
    row = ctx.row(MOOD_KEY)
    line = ""
    if row is not None:
        stance = row.get("stance")
        if isinstance(stance, Mapping):
            line = _text(stance.get("line"))
    line = line or _text(ctx.raw("self.stance"))
    return f"Stance: {line}" if line else ""


def _needs(ctx: Ctx) -> str:
    """§6 line 3: `Needs: <a · b>`, "any band `high` (all of them) else the
    first `moderate`", from `need_bands` {lane: none|moderate|high}."""
    bands: Mapping[str, Any] | None = None
    for key in NEED_KEYS:
        row = ctx.row(key)
        if row is None:
            continue
        bands = next((row[f] for f in NEED_BAND_FIELDS if isinstance(row.get(f), Mapping)), None)
        if bands is not None:
            break
    if bands is None:
        line = _text(ctx.raw("self.needs"))
        return f"Needs: {line}" if line else ""
    lanes = list(LANES) + sorted(k for k in bands if k not in LANES)
    high = [lane for lane in lanes if str(bands.get(lane) or "").lower() == "high"]
    if high:
        return "Needs: " + JOIN.join(high)
    moderate = next(
        (lane for lane in lanes if str(bands.get(lane) or "").lower() == "moderate"), ""
    )
    return f"Needs: {moderate}" if moderate else ""


def _body(ctx: Ctx) -> str:
    """§6 line 4: `Body: <vital lines> — worth mentioning if it feels honest
    to.`, "knob `soma_enabled`, `soma.json` fresh <= 1500 s, >= 1 vital
    `degraded`; order sight, room-sense, mind, memory-pressure, disk".

    Rule 94: a vital's `line` exists iff it is degraded, so walking the five in
    order and keeping the lines that exist *is* the ">= 1 degraded" condition.
    The freshness reason is the 06-23 scar: "never speak a stale `degraded`
    through a dead soma-tick".
    """
    if not ctx.soma_enabled:
        return ""
    row = ctx.row(SOMA_KEY)
    fallback = ctx.raw("self.soma")
    if row is None and isinstance(fallback, Mapping):
        row = fallback
    if row is None:
        return ""
    seen = as_epoch(_field(row, "updated", "ts", "updated_at", "last_seen"))
    if seen is None or (ctx.now - seen) > SOMA_FRESH_S:
        return ""
    vitals = row.get("vitals")
    lines: list[str] = []
    if isinstance(vitals, Mapping):
        for name in VITALS:
            vital = vitals.get(name)
            line = _text(vital.get("line")) if isinstance(vital, Mapping) else ""
            if line:
                lines.append(line)
        for name in sorted(k for k in vitals if k not in VITALS):
            vital = vitals.get(name)
            line = _text(vital.get("line")) if isinstance(vital, Mapping) else ""
            if line:
                lines.append(line)
    text = JOIN.join(lines) or _text(row)
    return f"Body: {text}{BODY_SUFFIX}" if text else ""


def _rest(ctx: Ctx) -> str:
    """§6 line 5: "`rest.json` enabled and fresh <= 90 s; groggy wording for
    90 s after `woke_from_rest_at`; then dozing / heavy-lidded (depth >= 0.5)
    / a little drowsy (depth > 0)".

    `state.rest` is the rest gate's own row (`docs/contracts/store.md`, task 11
    Part B): `w`, `resting`, `depth`, `ts`. Rest is "a continuous scalar with
    hysteresis, not an enum" (REWRITE-PLAN 6.1) and the three bands are how §6
    says that in words. An awake robot says nothing about rest -- there is no
    fourth band -- which is also what keeps the line off the tail on the turns
    it would say nothing.

    `enabled` and `woke_from_rest_at` are not on the row today (the gate's
    snapshot carries `w`, `resting`, `depth`, `ts`, `reason`), so both are read
    if present and fail open: a row that exists is a rest gate that ran, and an
    absent wake stamp is simply no groggy window.
    """
    value = ctx.raw(REST_KEY)
    if not isinstance(value, Mapping):
        line = _text(value)
        return f"Rest: {line}" if line else ""
    if value.get("enabled") is False:
        return ""
    seen = as_epoch(_field(value, "ts", "updated_at"))
    if seen is None or (ctx.now - seen) > REST_FRESH_S:
        return ""
    woke = as_epoch(value.get("woke_from_rest_at"))
    if woke is not None and 0.0 <= (ctx.now - woke) <= GROGGY_S:
        return "Rest: just up from a doze, still a little groggy."
    resting = bool(value.get("resting"))
    depth = value.get("depth")
    depth = float(depth) if isinstance(depth, (int, float)) and not isinstance(depth, bool) \
        else (1.0 if resting else 0.0)
    if resting:
        return "Rest: dozing."
    if depth >= REST_HEAVY_DEPTH:
        return "Rest: heavy-lidded."
    if depth > 0.0:
        return "Rest: a little drowsy."
    return ""


def _overheard(ctx: Ctx) -> str:
    """§6 line 6: `Overheard nearby (not addressed to you): "..." · "..."`,
    "entries <= 90 s", "last 3 x 60 chars".

    The prefix is the line's whole point: the floor gate let these through
    *without* a reply, and the model has to be told they were not addressed to
    it. Entries may be strings or the floor ring's `{ts, speaker, text}`
    mappings (`brain/turn/gates.py:857`); an entry with no `ts` is kept,
    because the ring itself is bounded and a missing stamp is not evidence of
    age.
    """
    value = ctx.raw("self.overheard")
    items: Sequence[Any]
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, Sequence):
        items = list(value)
    else:
        return ""
    kept: list[str] = []
    for item in items:
        seen = as_epoch(item.get("ts")) if isinstance(item, Mapping) else None
        if seen is not None and (ctx.now - seen) > OVERHEARD_FRESH_S:
            continue
        text = _text(item)
        if text:
            kept.append(text[:OVERHEARD_CHARS])
    kept = kept[-OVERHEARD_MAX:]
    if not kept:
        return ""
    return OVERHEARD_PREFIX + " " + JOIN.join(f'"{text}"' for text in kept)


def _taste(ctx: Ctx) -> str:
    """§6 line 7: the taste line, bare, "non-empty".

    Rule 120's precomputed line, written by `mind.taste` on every save
    ("Taste: you're drawn to ... · you're cool on ...").
    """
    row = ctx.row(TASTE_KEY)
    if row is not None:
        line = _text(row.get("line"))
        if line:
            return line
    return _text(ctx.raw("self.taste"))


def _concept(ctx: Ctx) -> str:
    """§6 line 8: the concept line, bare, "non-empty" (rule 120's second
    line: "Kinds of moments you've come to feel — ...")."""
    row = ctx.row(TASTE_KEY)
    if row is not None:
        line = _text(row.get("concept_line"))
        if line:
            return line
    return _text(ctx.raw("self.concept"))


def _lately(ctx: Ctx) -> str:
    """§6 line 9: `Lately: <lately_line>`, from `episodic.json` -- task 15."""
    line = _text(ctx.raw("self.lately"))
    return f"Lately: {line}" if line else ""


def _realign(ctx: Ctx) -> str:
    """§6 line 10: `Realign: <text>`, "a `reflection.json.realign` note
    <= 10 days old; `notable` first; one" -- the note's writer is task 15, the
    age gate is here."""
    value = ctx.raw("self.realign")
    if value is None:
        return ""
    seen = as_epoch(_field(value, "ts", "at", "updated_at"))
    if seen is None or (ctx.now - seen) > REALIGN_MAX_DAYS * 86_400:
        return ""
    line = _text(value)
    return f"Realign: {line}" if line else ""


def _goal(ctx: Ctx) -> str:
    """§6 line 11: `<goal_line>[ — a good moment to share if it fits]`, bare.

    The suffix is the reach-out gate's ("cooled" > 20 h, not quiet, > 1,800 s
    since the last social beat, fail CLOSED on a missing budget). Nothing
    writes `proactivity.reach_out` in this slice, so the gate would be closed
    on every turn and the suffix never printed; it is left to Part C, which
    owns the proposal path the gate exists to meter, along with §6 line 12.
    """
    return _text(ctx.raw("self.goal"))


def _intent(ctx: Ctx) -> str:
    """§6 line 13: `Holding an intent: <who> said they'd <what[:90]> (<when>)
    — gently follow up if the moment fits.`, "not quiet; oldest `open` + `due`
    durable intent", one.

    The row is `mind.route_intents_durable` (rule 147, cap 30): `{intents:
    [{ts, date, speaker, text, intent, when_hint, status}]}`. "Due" is not
    evaluated here -- `when_hint` is a phrase, not a timestamp, and deciding
    that a deferred commitment has come due is the route's job, not the
    block's -- so the oldest `open` intent is the one carried.
    """
    if _quiet(ctx.now, ctx.tz):
        return ""
    row = ctx.row(DURABLE_INTENT_KEY)
    intents = row.get("intents") if row is not None else None
    if isinstance(intents, Sequence) and not isinstance(intents, str):
        rows = [
            item for item in intents
            if isinstance(item, Mapping) and str(item.get("status") or "open") == "open"
        ]
        rows.sort(key=lambda item: as_epoch(item.get("ts")) or 0.0)
        if rows:
            item = rows[0]
            who = _text(item.get("speaker")) or "someone"
            what = _text(item.get("intent")) or _text(item.get("text"))
            if what:
                when = _text(item.get("when_hint"))
                when = f" ({when})" if when else ""
                return (f"Holding an intent: {who} said they'd "
                        f"{what[:INTENT_CHARS]}{when}{INTENT_SUFFIX}")
    line = _text(ctx.raw("self.intent"))
    return f"Holding an intent: {line}" if line else ""


def _with_you(ctx: Ctx) -> str:
    """§6 line 14: `With you: <display>...`, "room usable" -- the roster half
    is perception's (Phase 4) and the ritual clauses are task 15's; the line
    prints whatever its row holds."""
    line = _text(ctx.raw("self.with_you"))
    return f"With you: {line}" if line else ""


#: The order is §6's, top to bottom, and it is a priority order: the budget in
#: `blocks.render_self` drops whole lines from the end
#: (`docs/rules/brain-core.md` section 8's port note, D13).
LINES: tuple[LineSpec, ...] = (
    LineSpec("mood", "§6 line 1", (MOOD_KEY, "self.mood"), _mood),
    LineSpec("stance", "§6 line 2", (MOOD_KEY, "self.stance"), _stance),
    LineSpec("needs", "§6 line 3", (*NEED_KEYS, "self.needs"), _needs),
    LineSpec("body", "§6 line 4", (SOMA_KEY, "self.soma"), _body),
    LineSpec("rest", "§6 line 5", (REST_KEY,), _rest),
    LineSpec("overheard", "§6 line 6", ("self.overheard",), _overheard),
    LineSpec("taste", "§6 line 7", (TASTE_KEY, "self.taste"), _taste),
    LineSpec("concept", "§6 line 8", (TASTE_KEY, "self.concept"), _concept),
    LineSpec("lately", "§6 line 9", ("self.lately",), _lately),
    LineSpec("realign", "§6 line 10", ("self.realign",), _realign),
    LineSpec("goal", "§6 line 11", ("self.goal",), _goal),
    LineSpec("intent", "§6 line 13", (DURABLE_INTENT_KEY, "self.intent"), _intent),
    LineSpec("with_you", "§6 line 14", ("self.with_you",), _with_you),
)


def compose(state: Mapping[str, Any], *, now: float, soma_enabled: bool = True,
            tz: str = DEFAULT_TZ) -> list[str]:
    """The Self block's lines, in §6's order, before the budget.

    One pass over the rows `LiveBlockSource` already read for this turn, so
    the block is composed once per turn and reads nothing itself. A line whose
    renderer raises contributes nothing and the rest of the block still
    renders: a bad row in one engine's state must not cost the turn its self.
    """
    ctx = Ctx(state=state, now=now, soma_enabled=soma_enabled, tz=tz)
    lines: list[str] = []
    for spec in LINES:
        try:
            text = spec.render(ctx)
        except Exception:  # noqa: BLE001 - one bad row is not a lost turn
            _LOG.debug("self block: %s could not be rendered", spec.name, exc_info=True)
            continue
        if text and text.strip():
            lines.append(" ".join(text.split()))
    lines += integration_lines(state)
    return lines


def integration_lines(state: Mapping[str, Any]) -> list[str]:
    """Task 12 Part D: one line per **unreachable** integration, appended
    after §6's order.

    `docs/rules/brain-core.md` section 8 fixes the order above and this is a
    new kind of line, so it takes the lowest priority and the budget drops it
    first. The wording is not here: each row carries the sentence the
    integration that owns it wrote ("Music control is unavailable ..."), which
    is what turns `REWRITE-PLAN.md:497-498` into text -- "The model sees 'music
    control unavailable' as a FACT, not an error." A reachable integration says
    nothing, and one that has never been probed (`reachable` absent) says
    nothing either: the brain does not claim the music is down before it has
    looked.

    The three `INTEGRATION_LINES` names come first, in that order, then every
    other `integration.*` key the caller handed in, sorted -- so a source with
    more rows than `SELF_LINES` names still gets its line.
    """
    named = [key for key, _ in INTEGRATION_LINES]
    keys = named + sorted(
        key for key in state
        if key.startswith(INTEGRATION_PREFIX) and key not in set(named)
    )
    lines: list[str] = []
    for key in keys:
        value = state.get(key)
        if not isinstance(value, Mapping) or value.get("reachable") is not False:
            continue
        line = _text(value.get("line")) or f"{_text(value.get('name')) or key} is unavailable"
        if line:
            lines.append(line)
    return lines


# -- helpers ----------------------------------------------------------------
def _field(value: Any, *names: str) -> Any:
    if isinstance(value, Mapping):
        for name in names:
            if value.get(name) is not None:
                return value[name]
    return None


def _quiet(now: float, tz: str = DEFAULT_TZ) -> bool:
    """Rule 106's canonical wrap-aware quiet hours, defaults 23..08.

    The reason the wrap form is written out rather than the short one:
    commit `1ebc791` (2026-06-22), "some used the wrap-only form (TRUE 24/7
    for a same-day window like 1-7 -> silently zeroed the social/restless
    drives)".
    """
    try:
        hour = _dt.datetime.fromtimestamp(now, ZoneInfo(tz)).hour
    except Exception:  # noqa: BLE001 - a bad tz name must not cost the line
        hour = _dt.datetime.fromtimestamp(now).hour
    if QUIET_START == QUIET_END:
        return False
    if QUIET_START < QUIET_END:
        return QUIET_START <= hour < QUIET_END
    return hour >= QUIET_START or hour < QUIET_END
