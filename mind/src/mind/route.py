"""Route: the pressure formula, its five dampers, its gains and its hard gates.

`docs/rules/mind-affect.md` section 5 (rules 126-148). The module is **pure**
in the source and stays pure here: `resolve` takes a snapshot and returns a
decision; only `tick` touches the store.

The formula (rule 129, `inner_voice_route.py:416-418`):

    drive_net = bid + pressure - dampers.total
    act_p     = act_mult * (1 + g_affect) * max(0, drive_net)
    ready     = act_p >= ESCALATE_PRESSURE

and its recorded property, which is the reason it is written that way:
"never-alone-sufficient is STRUCTURAL -- no drive => drive_net 0 => act_p 0"
(2026-06-22). Affect is a *gain*, never a source: a robot with no impulse
cannot be talked into one by being in a good mood.

Discrepancy 4 is carried as found, not smoothed: the design doc lists four
dampers and the code has five (`resting`, added 2026-07-07), and the night is
gated by two different address flags -- the quiet **damper** lifts on a plain
address (rule 131) while the quiet **gain clamp** needs `addressed_strong`
(rule 140). Both are implemented as written.

State: one `state` row, `mind.route` (the `inner_voice.json` keys section 5
names), and `mind.route_intents_durable` (rule 147). The live intent ledger's
binds are `ledger` rows with `source = "intent"` -- one of the three values
migration 0007 adds, and it is the *utterance* intent, never soma's robot
on/off intent, which is `source = "soma"`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    clamp,
    half_life_scale,
    local_hour,
    quiet_hours,
    read_state,
    slug,
    truncate,
    write_state,
)

WRITER = "mind.route"
STATE = "mind.route"
DURABLE_STATE = "mind.route_intents_durable"
LEDGER_SOURCE = "intent"

#: Rule 126, `inner_voice_route.py:32`: "NOT `or now` -- 0.0 is falsy (the
#: recurring init trap)".
PRESSURE_HALFLIFE_S = 300.0
PRESSURE_FLOOR = 0.05
#: Rule 127, `inner_voice_route.py:35, 92`: "a near-dup ... decay instead of
#: ratcheting to an unbidden wake"; "a bind is novel by definition".
PRESSURE_CAP = 20.0
BIND_BONUS = 12.0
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
FEEL_REFRACT_S = 45.0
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
#: Rule 143, `inner_voice_route.py:460-474`: the feel channel's affect map.
#: Reason not recorded.
DRIVE_AFFECT = {
    "social": (0.15, 0.05, "affectionate"),
    "care": (0.05, 0.05, "thinking"),
    "curiosity": (0.05, 0.10, "curious"),
    "play": (0.20, 0.15, "excited"),
    "restless": (-0.05, 0.15, "focused"),
    "calm": (0.0, -0.10, "happy"),
}
DRIVE_AFFECT_DEFAULT = (0.05, 0.0, "thinking")
FEEL_SALIENCE_DIV = 5.0
FEEL_SALIENCE_LO, FEEL_SALIENCE_HI = 0.4, 1.4
#: Rule 145, `inner_voice_route.py:91`: "20 min: a stated intent older than
#: this can't bind (the decay guard)".
INTENT_TTL_S = 1200.0
INTENT_MAX = 12
INTENT_KEY_CHARS = 40
INTENT_TEXT_CHARS = 60
#: Rule 147, `inner_voice_route.py:136`: "review #16: intent follow-through".
DURABLE_MAX = 30
DURABLE_TEXT_CHARS = 200
DURABLE_INTENT_CHARS = 80
DURABLE_CUES = (
    "tomorrow",
    "tonight",
    "next week",
    "later",
    "this weekend",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
#: Rule 146: the detector-class edges. Port note: "re-derive: the detector
#: class list changes with the perception rewrite", so this is the shape with
#: the classes perception 6.3 will actually publish, not the Mac's list.
CLASS_SYNONYMS = {
    "cup": ("mug", "glass"),
    "mug": ("cup", "glass"),
    "bottle": ("flask", "thermos"),
    "book": ("notebook",),
    "phone": ("cellphone", "mobile"),
    "laptop": ("computer",),
}
#: Rule 148, `inner_voice_route.py:85`: kept as a *record*, not as behaviour --
#: "still bounds the deep_focus held-act flush", and `resolve` never reads it.
#: Rule 148's port note: "drop from route".
ACT_REFRACT_S_LEGACY = 600.0

#: Rule 132's capture regex, applied by the loop (Part C) over recent
#: utterances; the damper it stamps is this module's.
TOLD_SILENT_RE = re.compile(
    r"\b(be quiet|not now|shut up|hush|quiet down|leave me alone|stop talking)\b", re.IGNORECASE
)


# ---------------------------------------------------------------- pressure


def decay_pressure(
    pressure: Mapping[str, float], now: float, last_tick_at: float | None
) -> dict[str, float]:
    """Rule 126: `p *= 0.5^(dt/300)`, entries below 0.05 dropped.

    `dt` comes from `last_tick_at`, and `0.0` is a valid value for it: the
    source's comment is "NOT `or now` -- 0.0 is falsy (the recurring init
    trap)", so `None` and `0.0` are different here on purpose.
    """
    if last_tick_at is None:
        return {k: float(v) for k, v in pressure.items() if float(v) >= PRESSURE_FLOOR}
    scale = half_life_scale(PRESSURE_HALFLIFE_S, max(0.0, now - last_tick_at))
    out = {}
    for drive, value in pressure.items():
        decayed = as_float(value) * scale
        if decayed >= PRESSURE_FLOOR:
            out[str(drive)] = decayed
    return out


def add_pressure(
    pressure: dict[str, float],
    drive: str,
    salience: float,
    *,
    damp: bool = False,
    bind: bool = False,
) -> dict[str, float]:
    """Rule 127: accumulate, capped; a damped tick adds nothing but the bind bonus."""
    gain = 0.0 if damp else as_float(salience)
    if bind:
        gain += BIND_BONUS
    pressure[drive] = min(PRESSURE_CAP, as_float(pressure.get(drive)) + gain)
    return pressure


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
    deep_night_start: int = DEEP_NIGHT_START,
    deep_night_end: int = DEEP_NIGHT_END,
    tz: str = DEFAULT_TZ,
) -> Gates:
    hour = local_hour(now, tz)
    deep = (deep_night_start <= hour < deep_night_end) and not addressed_strong
    feel_gated = last_feel_at is not None and (now - last_feel_at) < FEEL_REFRACT_S
    return Gates(
        deep_night=deep,
        live_call=bool(live_call),
        private_moment=bool(private_moment) and not addressed_strong,
        feel_refractory=feel_gated,
    )


# ----------------------------------------------------------------- resolve


@dataclass
class Bid:
    """One tick's impulse, as the appraiser hands it over."""

    drive: str = "restless"
    salience: float = 0.0
    suggest: str = "note"  # "act" | "note" | "feel"
    impulse: str = ""
    bind: bool = False
    damp_pressure: bool = False


@dataclass
class Context:
    """Everything outside the bid that the formula reads."""

    now: float = 0.0
    quiet: bool = False
    addressed: bool = False
    addressed_strong: bool = False
    readiness: float = 0.0
    need_levels: Mapping[str, float] = field(default_factory=dict)
    need_acted_at: Mapping[str, float] = field(default_factory=dict)
    last_turn_at: float | None = None
    resting_depth: float = 0.0
    live_call: bool = False
    private_moment: bool = False
    act_mult: float = 1.0
    pressure_mult_need: float = 1.0
    pressure_mult_mood: float = 1.0
    taste_signal: float = 0.0
    tz: str = DEFAULT_TZ


def resolve(state: Mapping[str, Any], bid: Bid, ctx: Context) -> dict[str, Any]:
    """Rules 129-142: the whole decision, as one dict.

    The returned shape is the one the extraction says to "carry into the job
    ledger" (`mind-inner-voice.md` section 4.1): tier, decision, why, and every
    intermediate the console shows.
    """
    now = ctx.now
    pressure = decay_pressure(state.get("pressure") or {}, now, _last_tick(state))
    add_pressure(pressure, bid.drive, bid.salience, damp=bid.damp_pressure, bind=bid.bind)

    g_need, lane = need_gain(
        bid.drive,
        ctx.need_levels,
        now=now,
        need_acted_at=ctx.need_acted_at,
        pressure_mult_need=ctx.pressure_mult_need,
    )
    gains = Gains(
        need=g_need,
        mood=mood_gain(ctx.readiness, pressure_mult_mood=ctx.pressure_mult_mood),
        taste=K_TASTE * as_float(ctx.taste_signal),
        lane=lane,
    )
    gains = clamp_gains(gains, quiet=ctx.quiet, addressed_strong=ctx.addressed_strong)

    damp = dampers(
        now,
        last_act_at=_as_epoch(state.get("last_act_at")),
        quiet=ctx.quiet,
        addressed=ctx.addressed,
        addressed_strong=ctx.addressed_strong,
        told_silent_at=_as_epoch(state.get("told_silent_at")),
        last_turn_at=ctx.last_turn_at,
        lane=lane,
        resting_depth=ctx.resting_depth,
    )
    gate = gates(
        now,
        addressed_strong=ctx.addressed_strong,
        live_call=ctx.live_call,
        private_moment=ctx.private_moment,
        last_feel_at=_as_epoch(state.get("last_feel_at")),
        tz=ctx.tz,
    )

    bid_value = ACT_BID if bid.suggest == "act" else 0.0
    drive_net = bid_value + as_float(pressure.get(bid.drive)) - damp.total
    act_p = ctx.act_mult * (1.0 + gains.total) * max(0.0, drive_net)
    ready = act_p >= ESCALATE_PRESSURE

    # Rule 141: the tier resolution, in the source's order.
    tier, why = bid.suggest, ""
    if bid.suggest == "act":
        blocked = gate.blocked
        if blocked:
            tier, why = "note", f"act->note (gated: {blocked})"
        elif not ready:
            tier = "note"
            why = "muted" if ctx.act_mult <= 0 else (damp.why or "below_threshold")
        else:
            tier, why = "act", "act"
    elif bid.suggest == "note":
        if ready and not gate.blocked and not bid.damp_pressure:
            tier, why = "act", "escalate"
        else:
            why = damp.why or "note"
    elif bid.suggest == "feel":
        if gate.feel_refractory:
            tier, why = "hold", "feel_refractory"

    return {
        "tier": tier,
        "decision": tier,
        "why": why,
        "pressure": pressure,
        "act_pressure": act_p,
        "drive_net": drive_net,
        "need_gain": gains.need,
        "lane": lane,
        "mood_gain": gains.mood,
        "taste_gain": gains.taste,
        "affect_mult": gains.total,
        "dampers": damp.as_dict(),
        "gates": {
            "deep_night": gate.deep_night,
            "live_call": gate.live_call,
            "private_moment": gate.private_moment,
            "feel_refractory": gate.feel_refractory,
        },
        "ready": ready,
    }


def apply_decision(
    state: dict[str, Any], decision: Mapping[str, Any], bid: Bid, now: float
) -> dict[str, Any]:
    """Rule 142: what a decision does to the state. Pressure discharges on an act.

    "discharge the drive's pressure on a wake (recency damper takes over)".
    """
    pressure = dict(decision.get("pressure") or {})
    tier = str(decision.get("tier"))
    if tier == "act":
        state["last_act_at"] = now
        state["acts"] = as_int(state.get("acts")) + 1
        pressure[bid.drive] = 0.0
    elif tier == "feel":
        state["last_feel_at"] = now
        state["feels"] = as_int(state.get("feels")) + 1
    elif tier == "note":
        state["notes"] = as_int(state.get("notes")) + 1
    state["pressure"] = pressure
    state["last_tick_at"] = now
    return state


def feel_effect(drive: str, salience: float, impulse: str) -> dict[str, Any]:
    """Rule 143: the feel channel's (dv, da, tag), scaled by salience.

    `mind-inner-voice.md` records that these deltas were computed and then
    ignored downstream; task 14 Part C keeps them ignored and records it. The
    map is here because it is a route rule.
    """
    dv, da, tag = DRIVE_AFFECT.get(drive, DRIVE_AFFECT_DEFAULT)
    scale = clamp(as_float(salience) / FEEL_SALIENCE_DIV, FEEL_SALIENCE_LO, FEEL_SALIENCE_HI)
    return {"dv": dv * scale, "da": da * scale, "tag": tag, "nuance": impulse}


def cold_start(now: float | None = None) -> dict[str, Any]:
    """Rule 144: a torn or missing state cannot let the first present tick wake.

    Seeded to `now`, the recency damper is at full strength; `-inf` is used
    only when no `now` is given, which is the explicit test path.
    """
    seed = float("-inf") if now is None else now
    return {
        "pressure": {},
        "last_act_at": seed,
        "last_feel_at": seed,
        "last_tick_at": None,
        "acts": 0,
        "feels": 0,
        "notes": 0,
        "acts_today": 0,
        "acts_today_date": None,
        "last_curiosity_create_at": seed,
        "last_curiosity_decay_at": seed,
        "told_silent_at": None,
        "intents": [],
        "need_acted_at": {},
        "need_gains": {},
        "mood_gain": 0.0,
        "taste_gain": 0.0,
        "affect_mult": 0.0,
    }


def _last_tick(state: Mapping[str, Any]) -> float | None:
    value = state.get("last_tick_at")
    return None if value is None else as_float(value)


def _as_epoch(value: Any) -> float | None:
    if value is None:
        return None
    number = as_float(value, float("nan"))
    return None if number != number else number  # NaN check without importing math


# ------------------------------------------------------------------ intents


def intent_key(text: str) -> str:
    """Rule 145: an intent is refreshed by the first forty characters of its utterance."""
    return slug(text)[:INTENT_KEY_CHARS]


def add_intent(
    state: dict[str, Any],
    *,
    now: float,
    speaker: str,
    text: str,
    intent: str,
    fulfilling: Sequence[str] = (),
) -> dict[str, Any]:
    """Rule 145: the live ledger, TTL 1200 s, capped at twelve, refreshed by key."""
    key = intent_key(text)
    intents = [
        i
        for i in (state.get("intents") or [])
        if i.get("_key") != key
        and now - as_float(i.get("ts")) <= INTENT_TTL_S
        and not i.get("fired")
    ]
    intents.append(
        {
            "ts": now,
            "speaker": speaker,
            "text": text,
            "intent": truncate(intent, INTENT_TEXT_CHARS),
            "fulfilling": list(fulfilling),
            "fired": False,
            "_key": key,
        }
    )
    state["intents"] = intents[-INTENT_MAX:]
    return state


def match_intent(state: Mapping[str, Any], observed: str, now: float) -> dict[str, Any] | None:
    """Rule 146: whole-word or exact overlap, a class synonym, or a stem match.

    "binds were 0/26 in a week ... Validated live 2026-06-13". The first open,
    unexpired intent wins, and it fires once.
    """
    target = slug(observed)
    if not target:
        return None
    words = set(target.split())
    expanded = set(words)
    for word in words:
        expanded.update(CLASS_SYNONYMS.get(word, ()))
        if len(word) >= 3 and word.endswith("s"):
            expanded.add(word[:-1])
        expanded.add(word + "s")
    for entry in state.get("intents") or []:
        if entry.get("fired") or now - as_float(entry.get("ts")) > INTENT_TTL_S:
            continue
        candidate = slug(entry.get("intent") or entry.get("text") or "")
        if not candidate:
            continue
        cand_words = set(candidate.split())
        stems = {w[:-1] if len(w) >= 3 and w.endswith("s") else w for w in cand_words}
        if candidate == target or (expanded & cand_words) or (expanded & stems):
            return dict(entry)
    return None


def fire_intent(state: dict[str, Any], key: str, now: float) -> dict[str, Any]:
    """Rule 145: a fired intent is pruned, not left to match twice."""
    state["intents"] = [i for i in (state.get("intents") or []) if i.get("_key") != key]
    del now
    return state


def has_deferred_cue(text: str) -> str | None:
    """Rule 147: the deferred-time cue that makes an intent durable."""
    lowered = f" {slug(text)} "
    for cue in DURABLE_CUES:
        if f" {cue} " in lowered:
            return cue
    if re.search(
        r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2}\b",
        lowered,
    ):
        return "date"
    return None


def add_durable(
    durable: dict[str, Any],
    *,
    now: float,
    date: str,
    speaker: str,
    text: str,
    intent: str,
    when_hint: str,
) -> dict[str, Any]:
    """Rule 147: the durable side ledger, capped at thirty, every row `open`.

    Its reason is recorded as review #16, intent follow-through: a deferred
    commitment "would die there unseen" against the twenty-minute TTL.
    """
    intents = list(durable.get("intents") or [])
    intents.append(
        {
            "ts": now,
            "date": date,
            "speaker": speaker,
            "text": truncate(text, DURABLE_TEXT_CHARS),
            "intent": truncate(intent, DURABLE_INTENT_CHARS),
            "when_hint": when_hint,
            "status": "open",
        }
    )
    durable["intents"] = intents[-DURABLE_MAX:]
    return durable


# --------------------------------------------------------------------- tick


def load(store: StoreLike, now: float) -> dict[str, Any]:
    state = read_state(store, STATE)
    if not state:
        state = cold_start(now)
    return state


def tick(
    store: StoreLike, now: float, *, bid: Bid | None = None, ctx: Context | None = None
) -> dict[str, Any]:
    """One route tick: decay the pressure, resolve a bid if there is one, save.

    With no bid this is the decay half alone, which is what a tick with nothing
    to say should do -- and it is what makes the pressure ledger honest across
    ticks that never reached the appraiser (the presence gate, Part C).
    """
    state = load(store, now)
    ctx = ctx or Context(now=now, quiet=quiet_hours(now))
    ctx.now = now
    if bid is None:
        state["pressure"] = decay_pressure(state.get("pressure") or {}, now, _last_tick(state))
        state["last_tick_at"] = now
        write_state(store, STATE, state, writer=WRITER)
        return {"tier": "hold", "why": "no bid", "pressure": state["pressure"]}

    decision = resolve(state, bid, ctx)
    apply_decision(state, decision, bid, now)
    state["need_gains"] = {decision.get("lane") or "none": decision.get("need_gain")}
    state["mood_gain"] = decision.get("mood_gain")
    state["taste_gain"] = decision.get("taste_gain")
    state["affect_mult"] = decision.get("affect_mult")
    write_state(store, STATE, state, writer=WRITER)
    return decision


def record_bind(store: StoreLike, *, now: float, intent: Mapping[str, Any], observed: str) -> None:
    """One `ledger` row per bind, `source = "intent"`.

    The utterance intent, never soma's robot on/off intent: the two share a
    word and nothing else (`docs/contracts/store.md` puts soma's under
    `source = "soma"`).
    """
    append_ledger(
        store,
        LEDGER_SOURCE,
        {
            "event": "bind",
            "ts": now,
            "speaker": intent.get("speaker"),
            "intent": intent.get("intent"),
            "observed": observed,
            "key": intent.get("_key"),
        },
        writer=WRITER,
    )


# Rule 147's durable-intent reconciliation is NOT here, and route has no nightly
# half. It runs as the `intentions` faculty (`intentions.reconcile_durable`,
# registered at ORDER 54), which is where s4.5 puts it: becoming's reconcile of
# the durable ledger reads the digest, and route does not. The task 15 stub that
# stood here was removed in task 20 Part B.1 once the faculty existed.
