"""TASK 136, plan D2: the gate's own arithmetic, moved out of `route.py`.

**WHAT THIS IS AND WHY IT IS HERE RATHER THAN IN THE BRAIN.** D2 asks for the
formula, the five dampers and the hard gates to leave `route.py` and become the
MOMENT's gate. The brief said `brain/social/moment.py`; that is impossible as
written and the reason is the dependency direction, checked rather than assumed:
`mind/` imports nothing from `brain/`, and `brain/` imports `mind`. Putting this
arithmetic in the brain would leave `route.py` -- which still runs the router
whenever `BRAIN_SOCIAL_MOMENT` is off, which is every box today -- either
importing the brain (a cycle and a layering inversion) or keeping its own COPY of
the formula, which is the two-spellings fault this repo pays for most often.

So the math lives HERE, in the package both consumers may import, and there is
exactly one of it: `route.resolve` uses it for the knob-off path with its
behaviour unchanged, and the brain's moment gate uses it for the knob-on path
(planning's ruling, 2026-10-02, brief 136 amended).

**NOTHING HERE WAS REWRITTEN.** Every function, every constant and every
docstring below is the one that was in `route.py`, moved. Their tests moved with
them to `tests/rules/test_mind_gate.py` and **not one assertion changed** -- only
the import line, which is what makes this a move rather than a rewrite. If an
assertion had needed editing to go green, the results would say so.

WHAT STAYED IN `route.py`, deliberately: `match_intent`, `fire_intent`,
`record_bind`, `TOLD_SILENT_RE`, `DURABLE_STATE`, the intent store, `tick`,
`load`, `cold_start`, `resolve` itself and the pressure (`decay_pressure` and
`add_pressure`, which task 136 D1 also imports). Those are the mind loop's own
bookkeeping and its entry point; this module is the arithmetic a gate does.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .common import (
    DEFAULT_TZ,
    as_float,
    clamp,
    half_life_scale,
    local_hour,
)
from .common import pressure as _pressure

#: Rule 128, `inner_voice_route.py:33, 44`: "> theta, so a bare bid fires".
ESCALATE_PRESSURE = 14.0
ACT_BID = 16.0
#: Rule 130, `inner_voice_route.py:45-46`: ">= ACT_BID+PRESSURE_CAP, so a
#: just-fired act is fully suppressed" (`af34e05` 2026-06-13).
W_RECENCY = 40.0
ACT_RECOVER_S = 600.0
ADDRESSED_RECENCY_FACTOR = 1.0
#: Rule 131, `inner_voice_route.py:47`: "strong: only a near-maxed sustained
#: pull overcomes it; addressed lifts it".
W_QUIET = 22.0
#: Rule 132, `inner_voice_route.py:48-49`: "~10 min to fade, ~30 min to clear".
W_TOLD_SILENT = 26.0
TOLD_SILENT_HL_S = 600.0
TOLD_SILENT_FLOOR = 0.1
#: Rule 133, `inner_voice_route.py:50, 54`: "a lift fired the IV once per turn
#: (the 'butting in' Ryan saw, 2026-06-23)".
W_CONVERSING = 20.0
CONVERSING_WINDOW_S = 10.0
#: Rule 134, `inner_voice_route.py:55`: "matches quiet (22) at full depth,
#: deliberately ... never a veto" (`1127aba` 2026-07-07).
W_RESTING = 22.0
REST_FRESH_S = 90.0
#: Rule 136, `inner_voice_route.py:34`: the feel refractory and the deep-night
#: window. "the daily act cap was REMOVED per Ryan (2026-06-13: 'I don't want a
#: cap on acting')".
#: BRIEF 486 (seconds): THE 45 s IS PRESSURE (was `FEEL_REFRACT_S`, a feel
#: inside it held whatever its salience). The last feel leaves `FEEL_W`
#: halving every `FEEL_HL_S` (the old 45 s, a working value) against the
#: feel's want (`feel_want`: its salience over `FEEL_WANT_DIV`, floored at
#: `FEEL_WANT_MIN`): a feel at salience 5 waits about the old 45 s, one at
#: salience 10 or more is felt at any time.
FEEL_W = 2.0
FEEL_HL_S = 45.0
FEEL_WANT_DIV = 5.0
FEEL_WANT_MIN = 0.4
DEEP_NIGHT_START, DEEP_NIGHT_END = 2, 6
#: Rule 137, `inner_voice_route.py:69-70`: the need gate and its gain. The spec
#: started at 0.4 "A/B-vs-null"; the code ships 0.45 with "A/B'd".
NEED_GATE_FLOOR = 0.30
G_NEED = 0.45
#: Rule 138, `inner_voice_route.py:71`: "calibrated for the note-pull regime
#: (the bid case >=theta already fires); see SPEC section 8".
G_MOOD = 0.50
#: Rule 139, `inner_voice_route.py:73`: "< 1 so a +1 like can't reach a 2x
#: ceiling"; "D2: uncorroborated recognition never drives the gate".
K_TASTE = 0.40
TASTE_CONF_SOLO = 0.8
#: Rule 137: `LANE_OF_DRIVE`. `growth` has no drive that maps to it here, and
#: `calm` maps to nothing at all.
LANE_OF_DRIVE = {
    "social": "connection",
    "care": "connection",
    "restless": "stimulation",
    "play": "stimulation",
    "curiosity": "stimulation",
    "calm": None,
}

# ----------------------------------------------------------------- dampers


@dataclass(frozen=True)
class Dampers:
    """Rule 135: the five, their total, and the one that gets the blame."""

    recency: float = 0.0
    quiet: float = 0.0
    told_silent: float = 0.0
    conversing: float = 0.0
    resting: float = 0.0

    @property
    def total(self) -> float:
        return self.recency + self.quiet + self.told_silent + self.conversing + self.resting

    @property
    def why(self) -> str | None:
        pairs = (
            ("refractory", self.recency),
            ("quiet_hours", self.quiet),
            ("told_silent", self.told_silent),
            ("in_conversation", self.conversing),
            ("resting", self.resting),
        )
        name, value = max(pairs, key=lambda p: p[1])
        return name if value > 0 else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "recency": self.recency,
            "quiet": self.quiet,
            "told_silent": self.told_silent,
            "conversing": self.conversing,
            "resting": self.resting,
            "total": self.total,
            "why": self.why,
        }


def dampers(
    now: float,
    *,
    last_act_at: float | None,
    quiet: bool,
    addressed: bool,
    addressed_strong: bool,
    told_silent_at: float | None,
    last_turn_at: float | None,
    lane: str | None,
    resting_depth: float,
    addressed_recency_factor: float = ADDRESSED_RECENCY_FACTOR,
) -> Dampers:
    """Rules 130-134. Each damper is a subtraction, never a veto."""
    recency = 0.0
    if last_act_at is not None:
        recency = W_RECENCY * clamp(1.0 - (now - last_act_at) / ACT_RECOVER_S, 0.0, 1.0)
        if addressed_strong:
            recency *= addressed_recency_factor

    quiet_damp = W_QUIET if (quiet and not addressed) else 0.0

    told = 0.0
    if told_silent_at is not None and not addressed_strong:
        told = min(
            W_TOLD_SILENT,
            W_TOLD_SILENT * half_life_scale(TOLD_SILENT_HL_S, max(0.0, now - told_silent_at)),
        )
        if told < TOLD_SILENT_FLOOR:
            told = 0.0

    conversing = 0.0
    if (
        lane == "connection"
        and last_turn_at is not None
        and now - last_turn_at < CONVERSING_WINDOW_S
    ):
        conversing = W_CONVERSING  # not lifted by address, deliberately

    resting = W_RESTING * clamp(resting_depth, 0.0, 1.0)
    return Dampers(recency, quiet_damp, told, conversing, resting)


def resting_depth(rest_row: Mapping[str, Any] | None, now: float) -> float:
    """Rule 134's reader: `state.rest` when enabled and fresher than 90 s.

    The brain's gates are the row's sole writer (`docs/contracts/store.md`,
    `state.rest`); an absent or stale row is depth 0, which is the fail-open
    the whole mind uses.
    """
    if not isinstance(rest_row, Mapping):
        return 0.0
    ts = as_float(rest_row.get("ts_epoch"), 0.0) or 0.0
    from .common import epoch as _epoch

    parsed = _epoch(rest_row.get("ts")) or ts
    if not parsed or now - parsed > REST_FRESH_S:
        return 0.0
    if "enabled" in rest_row and not rest_row.get("enabled"):
        return 0.0
    return clamp(as_float(rest_row.get("depth")), 0.0, 1.0)


# ------------------------------------------------------------------- gains


@dataclass(frozen=True)
class Gains:
    need: float = 0.0
    mood: float = 0.0
    taste: float = 0.0
    lane: str | None = None

    @property
    def total(self) -> float:
        return self.need + self.mood + self.taste


def need_gain(
    drive: str,
    need_levels: Mapping[str, float],
    *,
    now: float,
    need_acted_at: Mapping[str, float] | None = None,
    pressure_mult_need: float = 1.0,
) -> tuple[float, str | None]:
    """Rule 137: the lane's level above the gate floor, ramped by recovery."""
    lane = LANE_OF_DRIVE.get(drive)
    if lane is None:
        return 0.0, None
    level = as_float((need_levels or {}).get(lane))
    acted = (need_acted_at or {}).get(lane)
    ramp_factor = 1.0 if acted is None else clamp((now - as_float(acted)) / ACT_RECOVER_S, 0.0, 1.0)
    drive_need = max(0.0, level - NEED_GATE_FLOOR) * ramp_factor
    return pressure_mult_need * G_NEED * drive_need, lane


def mood_gain(readiness: float, *, pressure_mult_mood: float = 1.0) -> float:
    """Rule 138."""
    return pressure_mult_mood * G_MOOD * as_float(readiness)


def taste_gain(
    *,
    stored_charge: float,
    recognition_conf: float,
    offered_this_tick: bool,
    concept_class: str,
    corroborated: bool,
) -> float:
    """Rule 139: recognition only counts when it was offered and is corroborated.

    "D2: uncorroborated recognition never drives the gate" -- a concept the
    appraiser named that no live cue supports needs confidence 0.8 before it
    is allowed to add anything.
    """
    if not offered_this_tick or concept_class != "situation":
        return 0.0
    if not corroborated and as_float(recognition_conf) < TASTE_CONF_SOLO:
        return 0.0
    return K_TASTE * as_float(stored_charge) * as_float(recognition_conf)


def clamp_gains(gains: Gains, *, quiet: bool, addressed_strong: bool) -> Gains:
    """Rule 140: at night affect may only subtract, and the trio still sums.

    "the displayed/A-B trio always sums to affect_mult", so each component is
    scaled by the same ratio rather than the total being clipped behind their
    backs.
    """
    if not (quiet and not addressed_strong):
        return gains
    total = gains.total
    clamped = min(0.0, total)
    if total == 0:
        return Gains(0.0, 0.0, 0.0, gains.lane)
    ratio = clamped / total
    return Gains(gains.need * ratio, gains.mood * ratio, gains.taste * ratio, gains.lane)


# ------------------------------------------------------------------- gates


@dataclass(frozen=True)
class Gates:
    """Rule 136: the hard gates. A gate is a veto; a damper is a subtraction."""

    deep_night: bool = False
    live_call: bool = False
    private_moment: bool = False
    feel_refractory: bool = False
    #: BRIEF 486: the last feel's pressure and the want it was read against.
    feel_pressure: float = 0.0
    feel_want: float = 1.0

    @property
    def blocked(self) -> str | None:
        if self.deep_night:
            return "deep_night"
        if self.live_call:
            return "live_call"
        if self.private_moment:
            return "private_moment"
        return None


def gates(
    now: float,
    *,
    addressed_strong: bool,
    live_call: bool = False,
    private_moment: bool = False,
    last_feel_at: float | None = None,
    feel_want: float = 1.0,
    deep_night_start: int = DEEP_NIGHT_START,
    deep_night_end: int = DEEP_NIGHT_END,
    tz: str = DEFAULT_TZ,
) -> Gates:
    hour = local_hour(now, tz)
    deep = (deep_night_start <= hour < deep_night_end) and not addressed_strong
    felt = _pressure(last_feel_at, now=now, weight=FEEL_W, half_life=FEEL_HL_S)
    return Gates(
        deep_night=deep,
        live_call=bool(live_call),
        private_moment=bool(private_moment) and not addressed_strong,
        feel_refractory=felt > float(feel_want),
        feel_pressure=felt,
        feel_want=float(feel_want),
    )


def feel_want(salience: float) -> float:
    """BRIEF 486: a feel's want against the last feel's pressure. PURE."""
    return max(FEEL_WANT_MIN, as_float(salience) / FEEL_WANT_DIV)

# ------------------------------------------------------- the formula itself
#
# D2's own line, lifted out of `resolve` so that the arithmetic has a NAME and
# the brain's gate and the mind's router cannot drift in how they compute it.


def drive_net(*, bid_value: float, pressure: float, damper_total: float) -> float:
    """`drive = max(0, value + pressure - dampers)` (plan D2).

    THE max IS AT THIS LEVEL AND NOT AFTER THE GAIN, which is the damper
    invariant: a dominating damper must zero the drive at EVERY gain, and a gain
    applied first would let a large multiplier rescue a bid the dampers had
    already refused. `resolve` has always computed it this way; naming it here is
    what lets a test assert the invariant against the formula rather than against
    a decision.
    """
    return max(0.0, float(bid_value) + float(pressure) - float(damper_total))


def act_probability(*, drive: float, gains_total: float, act_mult: float) -> float:
    """The gain applied AFTER the clamp, and the mute multiplier last.

    `act_mult` is 0 while muted, so a muted robot's `act_p` is 0 whatever the
    drive -- and that is a multiplier rather than a branch because muting is a
    STATE and not an exception (RYAN-DECISIONS 27: mute means stop listening, so
    the rungs this task builds are unaffected and only speech is blocked).
    """
    return float(act_mult) * (1.0 + float(gains_total)) * max(0.0, float(drive))

