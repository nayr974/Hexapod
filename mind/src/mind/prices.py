"""BRIEF 740 (1): THE CONSTANTS THAT PRICE WHAT IT BRINGS UP, AS CONSOLE SETTINGS.

Design `docs/research/what-it-brings-up-design-2026-12-01.md` 3.4 and section 7
row C. Each is a `knobs` row the console declares (`brain.console.knobs`
seeds `SETTINGS` with its default and what it prices) and the mind reads ONCE A
TICK (`read`): the gate's agenda pass (`brain.social.moment._agenda_candidates`)
hands the mapping to `agenda.to_candidate`, so a setting written now moves the
next tick's price. Nothing is cached: a write is read at the next tick.

Where each is spent:

* `price.notice`: a notice's want is its novelty times this
  (`brain.mind_loop.notice.want_of`), at the notice's own judgement. Its code
  value is 12 (`agenda.VALUE_BY_ORIGIN["notice"]`, since 592), not the 30 the
  design's table names.
* `price.in_view_salience`: the salience a curiosity springs back to when its
  thing is in view or its words are heard again (`curiosity.spike`,
  `brain.mind_loop.route_effects.spike_curiosity`), at the next spike.
* `price.topic.base`, `.per_work`, `.cap`: a reflection's price on the
  agenda. Since 369 and 373 loom's, reverie's and the mull's thoughts reach the
  agenda only as a worked `topic` (`topics.value_for`: 3 + 1 per piece of
  work, at most 7; design: "reflection at 4 to 7"); their own table entries
  (`VALUE_BY_ORIGIN["loom"]` 5, `"reverie"` 4, `"inner_life"` 4) price
  nothing, because an item of a raw origin is never a candidate
  (`agenda.is_raw`). At the candidate, from the work count the topic item
  carries (`agenda.Item.work`).
* `price.self`: what it may say of its own soul changing (`VALUE_BY_ORIGIN
  ["self"]`), at the candidate, for an item that took its origin's price.
* `price.base.found`, `.feed`, `.followup`, `.inner`, `.interest` (752):
  design 3.4's BASE. The
  producers name their value at the collect with the default BASE
  (`reach.value`); the candidate rescales it by setting / default.
* `price.cold_ask`: a cold ask's base (design 3.4: 5.0, times `consequence`),
  at the candidate.
* `price.voice.incidental`: the voice weight of a reaction to his own movement
  or routine (design 3.5: 0.15), at the candidate.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .common import as_float

log = logging.getLogger("mind.prices")


@dataclass(frozen=True)
class Setting:
    """One price as a console setting: its knob name, default, bounds and
    what it prices (the console's description, word for word)."""

    name: str
    default: float
    low: float
    high: float
    prices: str


NOTICE = "price.notice"
IN_VIEW_SALIENCE = "price.in_view_salience"
COLD_ASK = "price.cold_ask"
VOICE_INCIDENTAL = "price.voice.incidental"
#: The reflection origins whose table value is a setting.
REFLECTION: dict[str, str] = {"self": "price.self"}
#: A worked topic's price: base + per piece of work, capped (`topics.value_for`).
TOPIC_BASE = "price.topic.base"
TOPIC_PER_WORK = "price.topic.per_work"
TOPIC_CAP = "price.topic.cap"
#: Design 3.4's BASE for each new producer.
BASE: dict[str, str] = {"found": "price.base.found", "feed": "price.base.feed",
                        "followup": "price.base.followup", "inner": "price.base.inner",
                        #: BRIEF 752: the interest producer (`interests.agenda_items`).
                        "interest": "price.base.interest",
                        #: BRIEF 923 (d): a view it formed or changed lately
                        #: (`position.agenda_items`).
                        "position": "price.base.position"}

SETTINGS: tuple[Setting, ...] = (
    Setting(NOTICE, 12.0, 0.0, 30.0,
            "A notice's want: its novelty (1.0 = nothing like it seen or said) times "
            "this. Below 4 a notice is no item. Read at the next notice."),
    Setting(IN_VIEW_SALIENCE, 0.95, 0.0, 1.0,
            "The salience a curiosity springs back to when its thing is in view or "
            "its words are heard again. Read at the next spike."),
    Setting(TOPIC_BASE, 3.0, 0.0, 12.0,
            "A reflection's price on the agenda (loom, reverie, the mull's ideas, "
            "as a worked topic): this plus per_work for each piece of work, at most "
            "the cap. Read each tick."),
    Setting(TOPIC_PER_WORK, 1.0, 0.0, 6.0,
            "What each piece of work on a topic adds to its price. Read each tick."),
    Setting(TOPIC_CAP, 7.0, 0.0, 12.0,
            "The most a worked topic is priced at (under an intention's 12). Read "
            "each tick."),
    Setting(REFLECTION["self"], 4.0, 0.0, 12.0,
            "The price of a change in what it may say of itself. Read each tick."),
    Setting(BASE["found"], 8.0, 0.0, 16.0,
            "BASE of a finding it looked up (value = BASE x interest x fresh x new x "
            "grounded x link). Read each tick."),
    Setting(BASE["feed"], 8.0, 0.0, 16.0,
            "BASE of a headline from the feeds (value = BASE x interest x fresh x new "
            "x grounded x link). Read each tick."),
    Setting(BASE["followup"], 8.0, 0.0, 16.0,
            "BASE of a follow-up on his plan or an ended event (value = BASE x "
            "interest x fresh x new x grounded x link). Read each tick."),
    Setting(BASE["inner"], 8.0, 0.0, 16.0,
            "BASE of a thought of its own returned to on distinct days (landing G's "
            "producer; nothing writes one yet). Read each tick."),
    Setting(BASE["interest"], 8.0, 0.0, 16.0,
            "BASE of something it has been into: a top interest or strong taste of its "
            "own with evidence this week (value = BASE x interest x fresh x new x "
            "grounded x link). Read each tick."),
    #: BRIEF 923 (d): STARTS AT 8.0, LEVEL WITH `price.base.interest`: a view
    #: it worked out is a finding grown from its own interest (decision 331:
    #: its own opinions are what it brings up), so its interest term is 1 and
    #: a view formed today is 8 x new x link, over a quiet moment's floor
    #: (rung 4's 5 and the said-pressure's tail, about 6). It fades with the
    #: view's age (`position.VIEW_HL_S`, 2 days, no floor), so the old views
    #: do not crowd in: two weeks old it is 8 x 2^-7, about 0.06. Before 923
    #: a view ran at 1.26 to 7.39 (median 3.61) against floors of 6 to 11.
    Setting(BASE["position"], 8.0, 0.0, 16.0,
            "BASE of a view it formed or changed lately, told as something it wants "
            "to share (value = BASE x fade x new x grounded x link; fade halves every "
            "2 days). Starts at 8, level with an interest of its own. Read each tick."),
    Setting(COLD_ASK, 5.0, 0.0, 12.0,
            "Base of a question only he can answer, asked cold: times its consequence "
            "(1.0 his told line, plan, person or project; 0.6 found or thought; "
            "0.3 the camera alone). Read each tick."),
    Setting(VOICE_INCIDENTAL, 0.15, 0.0, 1.0,
            "Voice weight of a reaction to his own movement or routine: at 0.15 it "
            "cannot reach the remark's floor inside its shelf and is a look or the "
            "antennas. Directed or consequential reactions weigh 1.0. Read each tick."),
)
BY_NAME: dict[str, Setting] = {s.name: s for s in SETTINGS}
DEFAULTS: dict[str, float] = {s.name: s.default for s in SETTINGS}


#: THE ONE READ, spelled once: the gate's read-ahead holds this exact call
#: (`brain.social.moment.hold_tick_reads`), so the tick's read is taken off
#: the loop at every prefetch (BRIEF 557).
READ: tuple[tuple[Any, ...], dict[str, Any]] = (
    ("knobs",), {"where": {}, "order": "key asc", "limit": 1000})


def read(store: Any) -> dict[str, float]:
    """Every price setting now: the `knobs` row's value inside its bounds, its
    default with no row or an unreadable one. ONE read. Never raises."""
    out = dict(DEFAULTS)
    try:
        rows = store.query(*READ[0], **READ[1]) or ()
    except Exception:  # noqa: BLE001 - a read that fails prices at the defaults
        log.warning("prices: the knobs could not be read", exc_info=True)
        return out
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        spec = BY_NAME.get(str(row.get("key") or ""))
        if spec is None or row.get("value") is None:
            continue
        value = as_float(row.get("value"), spec.default)
        out[spec.name] = min(spec.high, max(spec.low, value))
    return out


def get(prices: Mapping[str, float] | None, name: str) -> float:
    """One setting from a tick's `read`, else its default. PURE."""
    if prices and name in prices:
        return float(prices[name])
    return DEFAULTS[name]


def one(store: Any, name: str) -> float:
    """One setting read now (a spike, a notice). Never raises."""
    spec = BY_NAME[name]
    try:
        row = store.get("knobs", name)
    except Exception:  # noqa: BLE001
        return spec.default
    if not isinstance(row, Mapping) or row.get("value") is None:
        return spec.default
    return min(spec.high, max(spec.low, as_float(row.get("value"), spec.default)))


__all__ = ["BASE", "BY_NAME", "COLD_ASK", "DEFAULTS", "IN_VIEW_SALIENCE", "NOTICE", "READ",
           "REFLECTION", "SETTINGS", "TOPIC_BASE", "TOPIC_CAP", "TOPIC_PER_WORK",
           "VOICE_INCIDENTAL", "Setting", "get", "one", "read"]
