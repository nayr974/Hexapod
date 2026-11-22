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
    quiet_hours,
    read_state,
    slug,
    truncate,
    write_state,
)

WRITER = "mind.route"
STATE = "mind.route"
DURABLE_STATE = "mind.route_intents_durable"
#: THE MEMBER INSIDE THAT ROW, exported because a reader and a writer must
#: share it as one constant (CLAUDE.md; brief 269 step 1). The console's route
#: page spelled it `rows` while every writer here spells it `intents`, so the
#: three intents tables read empty against a row holding ten -- and the
#: contract fixture that should have caught it was hand-written to the
#: reader's spelling with `writer="test"` rather than built by calling this
#: module, which is the fault underneath the fault.
DURABLE_MEMBER = "intents"
LEDGER_SOURCE = "intent"

#: Rule 126, `inner_voice_route.py:32`: "NOT `or now` -- 0.0 is falsy (the
#: recurring init trap)".
PRESSURE_HALFLIFE_S = 300.0
PRESSURE_FLOOR = 0.05
#: Rule 127, `inner_voice_route.py:35, 92`: "a near-dup ... decay instead of
#: ratcheting to an unbidden wake"; "a bind is novel by definition".
PRESSURE_CAP = 20.0
BIND_BONUS = 12.0
# ------------------------------------------------------- the gate's arithmetic
#
# TASK 136 D2: THE FORMULA, THE FIVE DAMPERS, THE GAINS AND THE HARD GATES MOVED
# TO `mind/gate.py` and are imported back here. `resolve` below is unchanged in
# behaviour -- it calls the same functions with the same arguments -- and this
# module keeps the BOOKKEEPING: the intent store, `match_intent`, `fire_intent`,
# `record_bind`, `TOLD_SILENT_RE`, `DURABLE_STATE`, `tick`, `load`, `cold_start`
# and the pressure.
#
# WHY NOT IN THE BRAIN, where brief 136 first put it: `mind/` imports nothing
# from `brain/` and `brain/` imports `mind`, so arithmetic in the brain would
# force this module either to import the brain (a cycle) or to keep a COPY --
# two spellings of one formula. The moment's gate imports it from here instead,
# so there is exactly one (planning's ruling, 2026-10-02).
from .gate import (  # noqa: E402  (after the constants it replaces)
    ACT_BID,
    ESCALATE_PRESSURE,
    K_TASTE,
    Gains,
    clamp_gains,
    dampers,
    feel_want,
    gates,
    mood_gain,
    need_gain,
)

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
#: BRIEF 590: `INTENT_MAX` (12) is gone (decisions 83 and 187). A stated
#: intent leaves by its own rule -- this TTL, or it fires once
#: (`match_intent`), or the same utterance refreshes it -- never because
#: others were stated after it.
INTENT_TTL_S = 1200.0
INTENT_KEY_CHARS = 40
INTENT_TEXT_CHARS = 60
#: Rule 147, `inner_voice_route.py:136`: "review #16: intent follow-through".
#: BRIEF 590: `DURABLE_MAX` (30) is gone. It cut the ledger at every add,
#: open rows with it, so the 31st commitment pushed the oldest out unseen --
#: the very death review #16 named. An open row leaves by its own rule (the
#: reconcile resolves or expires it, `intentions._reconcile_onto`, which also
#: keeps the closed history to its last ten).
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

#: Rule 132's phrase list, as a TUPLE so there is one declaration of the seven
#: and the regexes below are built from it. TASK 253: a second spelling of this
#: list is the fault `social/decide.py:_told_silent_re` already names -- "a
#: second copy here would be two spellings of one rule, and the first time
#: somebody added a phrase to one of them the sibling flag would stop meaning
#: what its name says". 253 needs a WIDER list for one reader and the same list
#: for the other two, which a single regex cannot be; deriving both from this
#: tuple is how the two lists stay one declaration.
TOLD_SILENT_PHRASES: tuple[str, ...] = (
    "be quiet", "not now", "shut up", "hush", "quiet down", "leave me alone",
    "stop talking",
)

#: TASK 253, RYAN-DECISIONS 98: the phrase Ryan asked for, and the ONLY entry
#: whose ordinary non-dismissal use is common ("I'm busy Thursday, remind me").
#: It is NOT in `TOLD_SILENT_RE` -- see `DISMISSAL_CANDIDATE_RE`.
DISMISSAL_EXTRA_PHRASES: tuple[str, ...] = ("i'?m busy",)


def _phrase_re(phrases: tuple[str, ...]) -> re.Pattern[str]:
    """`\b(a|b|c)\b`, case-insensitive, from one tuple. One spelling."""
    return re.compile(r"\b(" + "|".join(phrases) + r")\b", re.IGNORECASE)


#: Rule 132's capture regex, applied by the loop (Part C) over recent
#: utterances; the damper it stamps is this module's.
#:
#: **TASK 253 LEFT THIS LIST ALONE ON PURPOSE.** Its two readers --
#: `mind_loop/route_effects.capture_told_silent`, which stamps a GLOBAL
#: `told_silent_at` with no person in it, and `social/decide.py`'s sibling flag,
#: which decides nothing -- are NOT behind 253's confirmation. Widening this
#: regex would put "I'm busy Thursday" into the global damper at a site the
#: decision engine never sees, which is the very thing RYAN-DECISIONS 98 asks
#: to prevent. Ruled by the planning session 2026-10-22: the damper's own
#: confirmation is a separate brief if his worry reaches it.
TOLD_SILENT_RE = _phrase_re(TOLD_SILENT_PHRASES)

#: TASK 253: the CANDIDATE list, read only by `social/addressing.py` and only to
#: raise a candidate that the decision engine must confirm before
#: `Moment.withdraw` is called. A hit here buys nothing by itself.
DISMISSAL_CANDIDATE_PHRASES: tuple[str, ...] = (
    TOLD_SILENT_PHRASES + DISMISSAL_EXTRA_PHRASES
)
DISMISSAL_CANDIDATE_RE = _phrase_re(DISMISSAL_CANDIDATE_PHRASES)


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
        feel_want=feel_want(bid.salience),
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
        #: BRIEF 486: the last feel's pressure over this feel's want.
        if gate.feel_refractory:
            tier, why = "hold", "feel_pressure"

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
            "feel_pressure": round(gate.feel_pressure, 4),
            "feel_want": round(gate.feel_want, 4),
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
    """Rule 145: the live ledger, TTL 1200 s, refreshed by key. BRIEF 590: no
    count cuts it (it was capped at twelve)."""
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
    state["intents"] = intents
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
    """Rule 147: the durable side ledger, every new row `open`. BRIEF 590: no
    count cuts it (it was capped at thirty).

    Its reason is recorded as review #16, intent follow-through: a deferred
    commitment "would die there unseen" against the twenty-minute TTL.
    """
    intents = list(durable.get(DURABLE_MEMBER) or [])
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
    durable[DURABLE_MEMBER] = intents
    return durable


# --------------------------------------------------------------------- tick


def load(store: StoreLike, now: float) -> dict[str, Any]:
    state = read_state(store, STATE)
    if not state:
        state = cold_start(now)
    #: BRIEF 579: the caller's own top level (`discharge` and `tick` set
    #: keys on it); a read through the social read-ahead is a shared snapshot.
    return dict(state)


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


#: TASK 142 PART 3: how much of a drive's pressure ONE act discharges. "A
#: little": a quarter, so four such acts are worth one full `apply_decision`
#: discharge -- which is what the tier-`act` path already does by setting the
#: drive to 0.0 (`:334`). Expressed against that behaviour rather than typed as a
#: level, so the two cannot drift: this is a FRACTION of the full discharge and
#: the full discharge is still the thing a real act does.
PARTIAL_DISCHARGE = 0.25


def discharge(
    store: StoreLike, *, drive: str, now: float, fraction: float = PARTIAL_DISCHARGE,
) -> float:
    """Take a fraction of one drive's pressure off, and save. Returns what is left.

    Rule 142's discharge, brought forward for an act that is not a route
    decision: task 142 item 3's "looking at something new discharges a little
    restlessness (the design's F1 discharge, brought forward for this one act)".

    **THE DECAY RUNS FIRST, for the reason `tick`'s no-bid branch exists.** The
    pressure ledger is only honest if every read of it is aged to `now`; a
    discharge that subtracted from a stale number would credit this act with the
    decay that time had already done, and the act would look stronger the longer
    the gap before it. Same reason the no-bid tick decays rather than returning
    early.

    It writes `mind.route` with `WRITER`, the row's own writer, so there is one
    writer for the row and the caller needs no permission to its shape. The
    floor is 0.0 and never negative: a pressure below zero is not "very
    discharged", it is a quantity that has left its own range.
    """
    state = load(store, now)
    pressure = decay_pressure(dict(state.get("pressure") or {}), now, _last_tick(state))
    before = as_float(pressure.get(drive), 0.0)
    pressure[drive] = max(0.0, before * (1.0 - max(0.0, min(1.0, float(fraction)))))
    state["pressure"] = pressure
    state["last_tick_at"] = now
    write_state(store, STATE, state, writer=WRITER)
    return pressure[drive]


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
