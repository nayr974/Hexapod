"""Mood: core affect, the eleven episodes, the stance vector.

`docs/rules/mind-affect.md` section 1 (rules 1-71) is the specification and
every constant below cites its rule. `REWRITE-PLAN.md` 6.4 keeps this engine
"as rules, verbatim constants", and the extraction's discrepancy 9 is why the
reasons are thin: "Every core mood tunable arrived in one June snapshot with no
rationale in the repository, and the spec it cites is absent. They carry
verbatim without reasons; the rules table is where one changes."

What this module is not:

* No association ledger. Rules 54-56 are **dropped** (discrepancy 1: the source
  declared `affect_assoc.json` legacy on 2026-06-22, the tick's imprint no
  longer writes taste, and `taste.migrate` refuses to import it). Dislike
  capture (rule 57) stays, and its `taste.note` write is the whole of what the
  ledger used to be for.
* No model call. The Becoming day offset (rule 23) arrives as an
  *application* of a verdict -- `apply_day_offset` -- so the pure clamp is here
  and testable while the model call belongs to the scheduler job that carries a
  tier and a priority (6.4, re-derive).
* No rebalance and no weather (BRIEF 626). Rules 21-22's intra-day rebalance
  never had a model job in the port and `apply_rebalance` never had a caller;
  rule 11's weather never had a writer (the briefing integration carries no
  weather field). Both were removed rather than wired: wiring either is a new
  model call or a new outside source, not a connection. The
  `valence_baseline_offset` layer stays, decaying on rule 7's half-life, as the
  slot a later writer (630's leak into the slow layer) fills.

State: one `state` row, `mind.mood`, whose payload is `mood.json`'s keys
verbatim (`docs/rules/mind-affect.md`, State shapes). History: one `ledger` row
per tick, `source = "mood"`, which is rule 71's `mood_history.jsonl` re-derived
as the store rows `drives.chronic` reads back.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, NamedTuple

from .common import (
    DEFAULT_TZ,
    REFLECTIVE_SOURCES,
    StoreLike,
    append_ledger,
    as_float,
    clamp,
    decay,
    epoch,
    iso,
    local_date,
    local_dt,
    local_hour,
    once,
    pressure,
    ramp,
    read_room,
    read_state,
    row_writer,
    save_guarded,
    slug,
    truncate,
)

log = logging.getLogger("mind.mood")

#: `writer` on every row this module writes (`docs/contracts/store.md`: the
#: module name, where `source` is the kind).
WRITER = "mind.mood"
STATE = "mind.mood"
LEDGER_SOURCE = "mood"
STATE_VERSION = 1

# ------------------------------------------------------- 1.1 core and baselines

#: Rule 1, `mood.py:33`: resting valence. Reason not recorded ("rests at
#: content", the `ae4c0d9` 2026-06-10 snapshot).
BASE_V = 0.28
#: Rule 2, `mood.py:34`.
V_FLOOR, V_CEIL = -0.5, 1.0
#: Rule 3, `mood.py:35`.
A_FLOOR, A_CEIL = 0.0, 1.0
#: Rule 4, `mood.py:36-38`: `circadian(h) = CENTER + AMP * cos((h - PEAK)/24 * 2pi)`,
#: range 0.15 to 0.69.
CIRC_CENTER, CIRC_AMP, CIRC_PEAK_HOUR = 0.42, 0.27, 15.0
#: Rules 5-8, `mood.py:39-42`: the four half-lives of the baseline stack.
#: Rule 8's reason: "strongest at waking, faded by night, refreshed each
#: Becoming run".
HL_VALENCE_MIN = 240.0
#: **BRIEF 848 (2): THE SLOW LAYER SETTLES.** 846: it averaged 0.58 against a
#: rest of 0.28, its everyday nudges arriving faster than rule 13's return.
#: Every source is kept; the return is drawn as pressure that grows with the
#: distance `d` from the baseline: `dd/dt = -(ln 2 / HL) d (1 + c |d|)`, whose
#: closed form over `dt` is `d e / (1 + c |d| (1 - e))` with `e` the plain
#: half-life factor (`slow_return_decay`). `c` 0 is rule 13 exactly. A nudge
#: still lifts it, a run of them still holds it up a while, and the further it
#: sits the harder it is pulled. `c` is the console setting `SLOW_RETURN_KNOB`,
#: read at each tick (`slow_return`). Its default was fitted on 11-25 to 12-05
#: (848's bench replay of the rebuilt slow nudges): 48 brings the slow mean
#: from 0.581 to 0.376, within 0.10 of the rest. No cap, counter or timer.
SLOW_RETURN_KNOB = "mood.slow_return"
SLOW_RETURN = 48.0
SLOW_RETURN_MIN, SLOW_RETURN_MAX = 0.0, 200.0
SLOW_RETURN_DESCRIPTION = (
    "How hard the mood's slow layer is drawn back to rest, growing with its distance "
    "(0 is the plain 240 min half-life). Read at each mood tick.")
HL_AROUSAL_MIN = 90.0
HL_OFFSET_MIN = 480.0
HL_DAY_OFFSET_MIN = 1080.0
#: Rule 12, `mood.py:49-50`: "an unknown visitor still means you're not alone".
ALONE_VALENCE = -0.08
ALONE_AFTER_S = 3600.0
#: Rule 14, `mood.py:449-453`: when `why` may be cleared.
WHY_CLEAR_V, WHY_CLEAR_A, WHY_CLEAR_OFFSET = 0.06, 0.08, 0.03
#: Rule 15, `mood.py:45`: "big enough that one strong provocation can cross
#: into the angry zone".
NUDGE_CAP = 0.5
#: Rule 16, `mood.py:167-181`: the saturating add's range guard.
SOFT_ADD_EPS = 1e-6
#: Rule 17, `mood.py:471-480`: `recent_nudges` is capped at ten.
RECENT_NUDGES_MAX = 10
#: Rule 18, `mood.py:490-498`: `day_felt` keeps fourteen days.
DAY_FELT_DAYS = 14
#: Rule 19's REFLECTIVE-SOURCE FIREWALL, imported from its owner
#: (`mind/common.py`, task 183) rather than spelled again here. It used to be
#: a literal in this module and another in `residents.py`, which is how a
#: source could be reflective to the nightly pass and LIVED to this valence at
#: the same time.
#: Rule 20, `mood.py:314-341`: today's felt valence scale. "NEVER use today's
#: valence for a past date."
DAY_DV_SCALE = 0.4
#: Rule 21, `mood.py:47`: the `why` cap. (The rebalance clamp went with
#: `apply_rebalance`, BRIEF 626.)
WHY_CHARS = 80
#: Rule 23, `mood.py:43-44`: Becoming *sets* these; the arousal carry-over is
#: "the 'introspective last night -> less energized today' layer".
DAY_OFFSET_V_RANGE = (-0.20, 0.12)
DAY_OFFSET_A_RANGE = (-0.22, 0.12)
#: Rule 25, `reachy_common.py:207-209`: model-health alerting. Port note:
#: "re-derive: the rewrite's model calls carry tier and priority instead", so
#: the constants are recorded here and the alerting is not built.
MODEL_ALERT_THRESHOLD = 3
MODEL_ALERT_WINDOW_DAYS = 14
MODEL_ALERT_KEEP = 20

# ------------------------------------------------------ 1.2 presence nudges

#: Rule 26, `mood.py:56-62`: "the SINGLE source of truth ... presence.py no
#: longer hardcodes them". C1: "a warm/familiar face arriving brightens more".
N_ARRIVAL = (0.12, 0.18)
N_ARRIVAL_WARM = (0.20, 0.22)
N_ARRIVAL_COOL = (0.0, 0.10)
N_UNKNOWN = (0.0, 0.15)
N_DEPARTURE = (0.0, -0.08)
#: Rule 27, `presence.py:1883, 1899-1900`: which preset a warmth picks, and the
#: episode each arrival pairs with.
ARRIVAL_WARM_AT = 0.3
ARRIVAL_COOL_AT = -0.1
ARRIVAL_EPISODES = {
    "arrival_warm": ("affectionate", 0.4),
    "arrival": ("happy", 0.3),
    "arrival_cool": ("focused", 0.3),
    "unknown": ("surprised", 0.4),
}

# ----------------------------------------------------------- 1.3 episodes

#: Rule 30, `mood.py:71-72`: "internal vocabulary == the output's closed set".
EMOTION_TAGS = (
    "happy",
    "sad",
    "surprised",
    "curious",
    "thinking",
    "confused",
    "excited",
    "affectionate",
    "sleepy",
    "focused",
    "angry",
)
#: Rule 31, `mood.py:688-697`: nuance is truncated at eighty characters.
NUANCE_CHARS = 80
#: Rule 32, `mood.py:85-94`: per-source half-lives, minutes. e.g. presence is
#: "arrival spike -- bright welcome, dominant ~10 min, gone ~25".
EPISODE_HL_BY_SOURCE = {
    "presence": 10.0,
    "object": 12.0,
    "ritual": 12.0,
    "curiosity": 30.0,
    "goals": 35.0,
    "manual": 30.0,
    "appraise": 40.0,
    "replay": 20.0,
}
EPISODE_HL_MIN = 45.0
#: Rule 33, `mood.py:74`: an episode below this is deleted.
EPISODE_FLOOR = 0.08
#: Rule 34, `mood.py:75`: the floor a dominant episode must clear.
EPISODE_DOMINANT = 0.20

# ------------------------------------------------- 1.4 boredom and frustration

#: Rule 36, `mood.py:123-125`: "UNRELIEVED restlessness ramps into FRUSTRATION
#: over [BORED_FULL_MIN, here] (~3.5h more)". Both are zero at night.
BORED_AFTER_MIN = 75.0
BORED_FULL_MIN = 210.0
FRUST_FULL_MIN = 420.0
BORED_NIGHT_FROM, BORED_NIGHT_TO = 21, 6
#: Rule 37, `mood.py:129-132`: "Restlessness is an ACTIVATED state ... nudges
#: valence mildly down but arousal UP ... never decaying into sadness".
BORED_V_PULL, BORED_A_RISE = -0.10, 0.06
FRUST_V_PULL, FRUST_A_RISE = -0.18, 0.18
#: Rule 38, `mood.py:133-134`: "restless -> frustrated, not sad".
FRUST_EPISODE_AT = 0.05
FRUST_EPISODE_K = 0.55
FRUST_EPISODE_LO, FRUST_EPISODE_HI = 0.12, 0.7
BORED_LABEL_MIN = 0.30
#: Rule 40, `mood.py:135`: "Appraise/boredom/tick sources DON'T count (they're
#: the absence of engagement)".
ENGAGE_FRESH_S = 1500.0
ENGAGE_NUDGE_LOOKBACK = 8
NON_ENGAGING_NUDGE_SOURCES = frozenset({"tick", "boredom", "system", ""})

# --------------------------------------------------- 1.5 standing appraisal

#: Rules 42-48, in the order `mood.py:795-832` evaluates them: first match wins.
COOL_WARMTH_BELOW = 0.0
GOAL_FRESH_DAYS = 2.0
GOAL_STALL_DAYS = 4.0
IGNORED_AFTER_MIN = 45.0
ALONE_APPRAISE_AFTER_S = 2.0 * 3600.0
ABSENCE_WARMTH_MIN = 0.3
ABSENCE_CADENCE_MULT = 1.5
NIGHT_APPRAISE_FROM, NIGHT_APPRAISE_TO = 21, 6
CURIOSITY_SALIENCE_MIN = 0.6
CURIOSITY_QUESTION_CHARS = 40

# ------------------------------------------------ 1.6 objects and music

#: Rule 49, `mood.py:145`: older than this and objects are not trusted ("camera
#: off"), so novelty is not judged this tick.
ROOM_NOW_FRESH_S = 360.0
#: Rule 50, `mood.py:140`: a now-playing line older than this is not current.
MUSIC_FRESH_S = 1500.0
#: Rule 51, `mood.py:137-139`: "ONE gentle valence impulse per liked/disliked
#: track change (The Smile +0.20 -> +0.08; a -0.6 dislike -> -0.24)".
MUSIC_MIN_CHARGE, MUSIC_V_GAIN, MUSIC_A_GAIN = 0.12, 0.40, 0.12
#: Rule 52, `mood.py:142-144`: "don't re-react to the same class more than
#: ~1x/hour"; "first observation just sets a baseline (no startup burst)".
OBJECT_MIN_CHARGE = 0.30
#: **BRIEF 484 (10): NOT ONCE AN HOUR PER CLASS; THE LAST REACTION IS PRESSURE**
#: (decisions 83 and 187; was `OBJECT_COOLDOWN_S` 3600 s). A class's last
#: reaction (`object_seen_at`) leaves `OBJECT_W` halving every `OBJECT_HL_S`;
#: a sighting reacts while its `|charge|` (its want) clears it, else the hold
#: is named on the state row (`object_held`). WORKING VALUES: a class of
#: charge 0.5 waits the old hour, 0.8 about 20 min, a charge of 1.0 clears it
#: at any time. Nobody takes a mood reaction up, so it has no answered
#: half-life.
OBJECT_W = 1.0
OBJECT_HL_S = 3600.0
OBJECT_BAR = "object_pressure"
OBJECT_AFFECTIONATE_AT = 0.6
OBJECT_INTENSITY_K = 0.5
OBJECT_INTENSITY_LO, OBJECT_INTENSITY_HI = 0.12, 0.5
OBJECT_V_GAIN = 0.18

# --------------------------------------------------------- 1.7 dislike capture

#: Rule 57, `mood.py:705-743`: "positive episodes don't capture (the positive
#: path already works through valence)".
CAPTURE_TAGS = frozenset({"sad", "angry", "confused"})
CAPTURE_MIN_INTENSITY = 0.25
CAPTURE_MAX_INTENSITY = 0.6
CAPTURE_LABEL_MIN_CHARS = 3

# ------------------------------------------------------------ 1.8 stance

#: Rule 58, `mood.py:506`: the readiness scale, with its documented error --
#: steady-state readiness "settles slightly NEGATIVE (~-0.14 worst case)",
#: "accepted" (spec 2026-06-22).
READINESS_SCALE = 0.35
#: Rule 59, `mood.py:507`: approach is a deviation from `BASE_V`, not from the
#: layered baseline.
VAL_SCALE = 0.30
#: Rule 60, `mood.py:569-570`.
TALK_W_READINESS, TALK_W_APPROACH = 0.6, 0.4
#: Rule 61, `mood.py:508`: "own constant; NOT prosody's".
STANCE_FULL_INTENSITY = 0.6
#: Rule 62, `mood.py:513-525`: "`sad` lowers warmth/talk but NEVER mutes
#: readiness, per the locked Decision 3" (2026-06-22).
STANCE_DELTA: dict[str, dict[str, float]] = {
    "excited": {"readiness": 0.8, "warmth": 0.9, "talk": 0.9},
    "happy": {"readiness": 0.3, "warmth": 0.85, "talk": 0.7},
    "affectionate": {"approach": 0.7, "warmth": 0.95, "talk": 0.6},
    "curious": {"approach": 0.3, "talk": 0.6},
    "surprised": {"readiness": 0.7, "talk": 0.6},
    "thinking": {"talk": 0.3},
    "focused": {"talk": 0.2},
    "confused": {"talk": 0.3},
    "sad": {"warmth": 0.1, "talk": 0.15},
    "angry": {"readiness": 0.6, "warmth": 0.0, "talk": 0.3},
    "sleepy": {"readiness": -0.7, "talk": 0.2},
}
#: Rule 63, `mood.py:509-510`: the band edges. Readiness and approach are
#: signed; warmth and talk are 0..1.
BAND_SIGNED_LOW, BAND_SIGNED_HIGH = -0.33, 0.33
BAND_UNIT_LOW, BAND_UNIT_HIGH = 0.40, 0.60
#: Rule 64, `mood.py:536-550`: "Imperative, NOT permission (Ryan 2026-06-22,
#: 'too soft')".
STANCE_LINES = {
    ("readiness", "high"): "Keyed up — say what you notice; don't sit on it",
    ("readiness", "low"): "Low energy — be sparse; a line or nothing, and don't perform",
    ("warmth", "high"): "Warm — lead with it, openly",
    ("warmth", "low"): "Guarded — keep your distance; don't volunteer warmth you don't feel",
}
STANCE_JOIN = " · "
#: Rule 65, `inner_voice.py:1802-1820`: a consumer treats the stance as neutral
#: when the row is older than this. Port note: "in-process store makes this a
#: scheduler health rule", so the constant is carried and the *consumer* (the
#: self block, task 14 Part B) applies it.
MOOD_STALE_S = 22 * 60.0
NEUTRAL_STANCE = {"readiness": 0.0, "approach": 0.0, "warmth": 0.5, "talk": 0.5}

# ------------------------------------------------------ 1.9 label and line

#: Rule 66, `mood.py:46`.
NIGHT_AROUSAL = 0.22
#: **BRIEF 848 (846: the grid's warm band began at 0.15, under the rest 0.28,
#: so 84.6% of ticks were named bright, content or mellow and no tick was ever
#: irritable, sullen or angry): THE BANDS SIT ABOUT THE RESTING POINT.** Within
#: `NEUTRAL_HALF` of `BASE_V` the mood is named by the grid's neutral word; a
#: warm name is earned above that and a cold one below. One width, read by
#: every namer through `name_mood`. 0.10 is a tenth of the scale's upper side
#: and puts the cold cells inside what a bad stretch produced (846: the three
#: days before 627 sat at 0.14 to 0.29, the lowest tick since 0.098).
NEUTRAL_HALF = 0.10
DROWSY_V_AT = BASE_V - NEUTRAL_HALF
#: Rule 67, `mood.py:250-251`: the energy and band edges of the label grid.
ENERGY_QUIET_BELOW, ENERGY_LIVELY_ABOVE = 0.34, 0.62
BAND_WARM_AT, BAND_NEUTRAL_AT = BASE_V + NEUTRAL_HALF, BASE_V - NEUTRAL_HALF  # 848
#: Rule 68, `mood.py:252-253`: "a core-affect LABEL, not a 12th emotion tag".
RESTLESS_A_MAX, RESTLESS_V_MAX = 0.72, 0.30
#: Rule 69, `mood.py:254-267`: "activated + unpleasant -> anger"; "deactivated
#: + unpleasant -> sadness".
LABEL_GRID: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    "lively": {
        "warm": ("bright", ("excited", "happy")),
        "neutral": ("alert", ("curious", "surprised")),
        "negative": ("angry", ("angry",)),
    },
    "moderate": {
        "warm": ("content", ("happy", "affectionate")),
        "neutral": ("steady", ("curious",)),
        "negative": ("irritable", ("angry",)),
    },
    "quiet": {
        "warm": ("mellow", ("affectionate",)),
        "neutral": ("subdued", ("thinking",)),
        "negative": ("sullen", ("sad",)),
    },
}
#: Rule 70, `mood.py:279-297`: when the leaning is printed. (BRIEF 629: the
#: underneath words are printed always, so `LINE_UNDERNEATH_AT` went.)
LINE_LEAN_V_AT = 0.3
LINE_LEAN_A_AT = 0.75


# ------------------------------------------- BRIEF 627: the fast layer, momentum

#: **BRIEF 627, decision 231: "a second tier of more elastic mood ... [that]
#: can react and swing more in conversation ... but it reverts somewhat
#: quickly to the baseline".** The SLOW layer is everything above (rule 13's
#: half-lives, the circadian baseline, the day offsets, rules 15-18's
#: saturating nudge), kept on the row as `slow_valence`/`slow_arousal`. Over
#: it a FAST offset, `fast_valence`/`fast_arousal`, that decays to zero on
#: these two half-lives, minutes. Valence settles a little faster than
#: arousal, which is the slow layer's order reversed on purpose: a provocation
#: leaves the robot keyed up a while after it stops feeling sour. Working
#: values, chosen so the brief's hour holds after a burst (four dislikes three
#: minutes apart, about -0.46, are under a hundredth an hour on).
HL_FAST_VALENCE_MIN = 10.0
HL_FAST_AROUSAL_MIN = 12.0
#: The fast layer is wide: it may carry the felt mood across the whole scale,
#: and no further -- each push is clamped to the room the slow layer leaves,
#: so `slow + fast` is the felt mood exactly at the push.
#: **MOMENTUM, decisions 83 and 187: pressure and decay, no counter, no cap.**
#: Each push leaves a TRACE for its cause, signed by its direction, that halves
#: every `HL_TRACE_MIN`; a push the same way for that cause is multiplied by
#: `trace_mult(|trace| + TRACE_CROSS_W * (the same-signed traces of other
#: causes))` -- about `1 + that` while it is small, never `MULT_MAX` (948).
#: A cause lingers longer than the feeling it caused: three dislikes ten
#: minutes apart still build (decision 231: "if I keep doing something it
#: doesn't like it's mood shift should accellerate").
#: **BRIEF 847 (846: likes landed at 5.2 times their asked size, `day_felt` sat
#: at 1.0, dislikes at the ceiling moved nothing): NOTHING IS BANKED.** A trace
#: moves only by the share of its push that LANDED, so a push the ceiling or
#: the floor absorbed adds nothing and a trace cannot grow while the state has
#: no room its way. A push the other way is never spent on its cause's trace:
#: it lands, and unwinds that trace by what it applied.
HL_TRACE_MIN = 30.0
#: "Traces for different causes add weakly": a quarter of their weight.
TRACE_CROSS_W = 0.25
#: **BRIEF 948 (12-06 03:32Z: a like landed at 59 times its size, +3.65
#: valence, its cause's trace at 58): NOTHING IS PURELY ADDITIVE.** A trace was
#: `t + s` per renewal and the multiplier `1 + |t| + 0.25 * others`, so a cause
#: renewed faster than it fades, or many causes at once, had no bound. Now
#: both are bounded by their SHAPE, not a clamp after the fact:
#:   * a renewal the same way moves the trace `T - (T - |t|) * exp(-s / T)`,
#:     each repeat adding less the nearer it is to `TRACE_MAX`, which it
#:     approaches and cannot pass (a trace above it, a row from before, is
#:     drawn down to it); a push the other way takes away its whole `s`,
#:     faster than agreement adds; it fades on `HL_TRACE_MIN` as before;
#:   * the multiplier is `1 + (M - 1) * (1 - exp(-x / (M - 1)))`, `x` the old
#:     `|own| + TRACE_CROSS_W * others`: `1 + x` for a small `x` (the design's
#:     momentum, decision 231), approaching `MULT_MAX` and never reaching it.
#: One exchange at most: strength 2 under `MULT_MAX` is under 0.12 x 3 = 0.36
#: of fast valence (`EXCHANGE_MOVE_MAX`).
TRACE_MAX = 4.0
MULT_MAX = 3.0
#: A trace under this is gone (decay prunes it; it is not a cap on how many).
TRACE_FLOOR = 0.02
#: A cause key's longest spelling on the row.
CAUSE_CHARS = 80
#: A turn's-end verdict (628's appraisal) of strength 1, the unit pushes are
#: measured in: a dislike sours and keys up a little, a like brightens. One
#: alone is under a tenth of the scale ("once, more or less no change").
DISLIKE = (-0.06, 0.03)
LIKE = (0.06, 0.02)
#: One push of `DISLIKE`'s size is one unit of trace.
TRACE_UNIT = math.hypot(*DISLIKE)
#: An episode raised pushes the fast layer by `FAST_EPISODE_GAIN * intensity`
#: along its tag's direction in (valence, arousal), so the eleven tags and the
#: two numbers tell one story. The directions follow rule 69's label grid
#: (angry: activated and unpleasant; sad: deactivated and unpleasant; sleepy:
#: low energy, no valence) and rule 62's stance deltas.
FAST_EPISODE_GAIN = 0.15
EPISODE_DIRECTION: dict[str, tuple[float, float]] = {
    "happy": (1.0, 0.3),
    "excited": (0.8, 0.8),
    "affectionate": (1.0, -0.1),
    "curious": (0.4, 0.4),
    "surprised": (0.1, 0.9),
    "thinking": (0.0, -0.2),
    "focused": (0.2, 0.3),
    "confused": (-0.5, 0.2),
    "sad": (-1.0, -0.5),
    "angry": (-1.0, 0.8),
    "sleepy": (0.0, -1.0),
}

# ------------------------------------- BRIEF 629: the line, the trend, the voice

#: **BRIEF 629, decision 231 ("more noticable"): THE LINE IN FINER WORDS.** The
#: grid above has three valence bands and three energy bands, so a shift rarely
#: changed a word of the line. The line now names the felt mood by a word per
#: TENTH of each scale: valence in steps of `FEEL_V_STEP` around the resting
#: valence `BASE_V` (the scale is 1.5 wide, a tenth of it 0.15, so every
#: shift of a tenth crosses at least one edge), arousal in steps of
#: `FEEL_A_STEP` (the scale is 1 wide). The valence word comes from one of two
#: ladders: under the rest, an activated sour mood is irritation and a
#: deactivated one sadness (rule 69's own split); over it, an activated bright
#: mood is cheer and a deactivated one ease. The grid's `label` stays what it
#: was for every other reader (the inner life's brief, `say`, reach_out).
FEEL_V_STEP = 0.1
FEEL_A_STEP = 0.1
#: The arousal at and above which the sour ladder is irritation, and the
#: bright ladder is cheer rather than ease.
FEEL_SOUR_ACTIVE_AT = 0.55
FEEL_BRIGHT_ACTIVE_AT = 0.5
#: Index 0 is the resting band; index k is k steps from it.
FEEL_SOUR_ACTIVE = ("content", "a little prickly", "irritated", "annoyed", "cross",
                    "angry", "furious", "seething")
FEEL_SOUR_QUIET = ("content", "a little flat", "out of sorts", "unhappy", "glum",
                   "sad", "miserable", "desolate")
FEEL_BRIGHT_ACTIVE = ("content", "pleased", "cheerful", "happy", "bright",
                      "delighted", "elated", "exhilarated")
FEEL_BRIGHT_QUIET = ("content", "at ease", "comfortable", "warm", "fond",
                     "glowing", "serene", "blissful")
#: One word per tenth of arousal, 0.0 to 1.0.
FEEL_ENERGY = ("nearly asleep", "drowsy", "sluggish", "quiet", "even", "awake",
               "lively", "keyed up", "wound up", "buzzing")

#: **BRIEF 629: THE TREND.** While the fast layer is off its rest by at least
#: `TREND_AT` the line says which way it is going: AWAY from the slow layer
#: while the last push (`fast_last`) is fresh and went the same way ("getting
#: irritated", "getting low", "cheering up"; on arousal alone "getting keyed
#: up", "winding down"), and back toward it otherwise ("settling"). Fresh is
#: the fast valence's own half-life: past it the push has lost half of itself.
TREND_AT = 0.03
TREND_FRESH_S = HL_FAST_VALENCE_MIN * 60.0
TREND_SOUR_ACTIVE = "getting irritated"
TREND_SOUR_QUIET = "getting low"
TREND_BRIGHT = "cheering up"
TREND_KEYED = "getting keyed up"
TREND_WINDING = "winding down"
TREND_SETTLING = "settling"
#: **BRIEF 629: THE CAUSE**, from 627's traces: the strongest live trace the
#: same way as the fast layer, in words ("Ryan cut it off"). A trace past this
#: many units of push is more than one push: "again and again".
CAUSE_AGAIN_AT = 1.5
CAUSE_AGAIN = "again and again"
#: The whos that are kinds of thing, not people, in a cause key.
CAUSE_THINGS = {"music": "the music", "object": "the"}

#: **BRIEF 629 (1): THE FELT MOOD IN THE VOICE.** Every reply's speech starts
#: from it (`voice_mood`): the dominant episode's tag and intensity, or, when
#: the felt valence says more than that, the grid's leaning tag at a strength
#: of how far the felt valence is from its rest, in units of `VOICE_FULL_V`
#: (half the scale under the rest: the floor is a full-strength voice).
VOICE_FULL_V = 0.5


# ------------------------------------------------------------------ formulas


def circadian(hour: float) -> float:
    """Rule 4: the arousal baseline's daily cosine, peaking at 15:00."""
    return CIRC_CENTER + CIRC_AMP * math.cos((hour - CIRC_PEAK_HOUR) / 24.0 * 2.0 * math.pi)


def soft_add(cur: float, d: float, baseline: float, lo: float, hi: float) -> float:
    """Rule 16, the saturating add (`mood.py:167-181`).

    The docstring it carries is the reason it exists: "mood used to pin at the
    +1.0 ceiling, so negatives could never form and 'restless' (needs v<0.30)
    was unreachable".
    """
    baseline = clamp(baseline, lo, hi)
    if d > 0:
        if cur <= baseline:
            f = 1.0
        else:
            span = hi - baseline
            f = 1.0 if span <= SOFT_ADD_EPS else clamp((hi - cur) / span, 0.0, 1.0)
    elif d < 0:
        if cur >= baseline:
            f = 1.0
        else:
            span = baseline - lo
            f = 1.0 if span <= SOFT_ADD_EPS else clamp((cur - lo) / span, 0.0, 1.0)
    else:
        f = 1.0
    return clamp(cur + d * f, lo, hi)


def bored_frustration(idle_min: float, hour: int) -> tuple[float, float]:
    """Rule 36: the two ramps, both zero between 21:00 and 06:00.

    BRIEF 626: `idle_min` is WAKING idle (`waking_idle_min`), so the night
    term that holds both at zero does not also age them.
    """
    if hour >= BORED_NIGHT_FROM or hour < BORED_NIGHT_TO:
        return 0.0, 0.0
    bored = ramp(idle_min, BORED_AFTER_MIN, BORED_FULL_MIN)
    frust = ramp(idle_min, BORED_FULL_MIN, FRUST_FULL_MIN)
    return bored, frust


def waking_idle_min(since: float, now: float, tz: str = DEFAULT_TZ) -> float:
    """BRIEF 626: the minutes from `since` to `now` outside 21:00 to 06:00 local.

    The idle time that feeds boredom and frustration. Rule 36 holds both at
    zero through the night, and until 626 the idle kept ageing behind that
    zero, so at 06:00 both jumped to 1.0 and `angry` was raised on the first
    tick: a cliff made by a clock that ran all night. Counting waking time
    only, 06:00 resumes from the evening's value and each climbs by its own
    ramp (decision 231: "a mildly grumpy waking that worsens if it stays
    ignored"). A pure function of the two instants: no timer, no counter, and
    `last_engaged_at` (which `drives.restless_level` also reads) is untouched.
    Each night is taken on its own local dates, so a DST night is as long as
    it really is.
    """
    if now <= since:
        return 0.0
    zone = local_dt(since, tz).tzinfo
    night = 0.0
    day = local_dt(since, tz).date() - _dt.timedelta(days=1)
    last = local_dt(now, tz).date()
    while day <= last:
        start = _dt.datetime.combine(day, _dt.time(BORED_NIGHT_FROM), zone).timestamp()
        end = _dt.datetime.combine(day + _dt.timedelta(days=1), _dt.time(BORED_NIGHT_TO),
                                   zone).timestamp()
        night += max(0.0, min(now, end) - max(since, start))
        day += _dt.timedelta(days=1)
    return max(0.0, now - since - night) / 60.0


def valence_baseline(
    *,
    alone: bool = False,
    bored: float = 0.0,
    frustration: float = 0.0,
    offset: float = 0.0,
    day_offset_v: float = 0.0,
) -> float:
    """Rule 9 (`mood.py:300-311`). Every term is a documented layer.

    BRIEF 626: rule 11's weather term is gone (it never had a writer)."""
    return (
        BASE_V
        + (ALONE_VALENCE if alone else 0.0)
        + BORED_V_PULL * bored
        + FRUST_V_PULL * frustration
        + offset
        + day_offset_v
    )


#: **BRIEF 848 (3), planning: A STRETCH AWAKE WITH NOBODY IS A SLOPE.**
#: Flatness, not sadness: the arousal baseline is lowered by `alone_flat` of
#: the WAKING minutes since the room was last empty (`empty_since`, rule 12;
#: `waking_idle_min`, so the night ages nothing), in the slow return's form:
#: pressure small at first that grows the longer it lasts, toward
#: `ALONE_FLAT_MAX`, the mirror of an arrival's arousal lift (`N_ARRIVAL`'s
#: 0.18). `x = 1 - e` with `e` the arousal layer's own half-life factor
#: (`HL_AROUSAL_MIN`), and flatness `ALONE_FLAT_MAX x^2 (1 + c) / (1 + c x)`
#: with `c` the slow return's -- 0 at the first minute, continuous at every
#: minute, the full mirror only in the long run. Someone arriving clears
#: `empty_since`, so it goes with the arrival's own push. No constant marks an
#: hour, no flag marks a stretch.
ALONE_FLAT_MAX = N_ARRIVAL[1]


def alone_flat(minutes_alone: float, slow_return: float = SLOW_RETURN) -> float:
    """BRIEF 848 (3): the arousal the time alone takes off the baseline."""
    if minutes_alone <= 0:
        return 0.0
    x = 1.0 - math.pow(0.5, minutes_alone / HL_AROUSAL_MIN)
    c = max(0.0, slow_return)
    return ALONE_FLAT_MAX * x * x * (1.0 + c) / (1.0 + c * x)


def minutes_alone(state: Mapping[str, Any], now: float, tz: str = DEFAULT_TZ) -> float:
    """BRIEF 848 (3): the waking minutes since the room was last empty; 0
    while anyone is here."""
    since = state.get("empty_since")
    if since is None:
        return 0.0
    return waking_idle_min(as_float(since, now), now, tz)


def arousal_baseline(
    hour: float, *, bored: float = 0.0, frustration: float = 0.0, day_offset_a: float = 0.0,
    alone_min: float = 0.0, slow_return: float = SLOW_RETURN,
) -> float:
    """Rule 10 (`mood.py:343-348`): "restless = keyed UP, not sleepy".
    BRIEF 848 (3): less `alone_flat` of the waking minutes alone."""
    return (circadian(hour) + BORED_A_RISE * bored + FRUST_A_RISE * frustration + day_offset_a
            - alone_flat(alone_min, slow_return))


def episode_half_life(source: str | None) -> float:
    """Rule 32: exact source, then the prefix before ':', then the default."""
    key = (source or "").strip()
    if key in EPISODE_HL_BY_SOURCE:
        return EPISODE_HL_BY_SOURCE[key]
    prefix = key.split(":", 1)[0]
    return EPISODE_HL_BY_SOURCE.get(prefix, EPISODE_HL_MIN)


def build_intensity(cur: float, incoming: float) -> float:
    """Rule 31: "diminishing-returns build (re-firing deepens but saturates)"."""
    return clamp(cur + clamp(incoming, 0.0, 1.0) * (1.0 - cur), 0.0, 1.0)


def dominant(episodes: Mapping[str, Mapping[str, Any]]) -> str | None:
    """Rule 34: the strongest episode at or above `EPISODE_DOMINANT`."""
    best: tuple[float, str] | None = None
    for tag, ep in episodes.items():
        intensity = as_float(ep.get("intensity"))
        if intensity >= EPISODE_DOMINANT and (best is None or intensity > best[0]):
            best = (intensity, tag)
    return None if best is None else best[1]


def stance(
    valence: float,
    arousal: float,
    *,
    hour: float,
    bored: float = 0.0,
    frustration: float = 0.0,
    day_offset_a: float = 0.0,
    episode: tuple[str, float] | None = None,
) -> dict[str, Any]:
    """Rules 58-64: the vector, its bands and the imperative line."""
    base_a0 = circadian(hour) + day_offset_a
    arousal_core = arousal - BORED_A_RISE * bored - FRUST_A_RISE * frustration
    readiness = clamp((arousal_core - base_a0) / READINESS_SCALE, -1.0, 1.0)
    approach = clamp((valence - BASE_V) / VAL_SCALE, -1.0, 1.0)
    warmth = clamp(0.5 + 0.5 * approach, 0.0, 1.0)
    talk = clamp(0.5 + 0.5 * (TALK_W_READINESS * readiness + TALK_W_APPROACH * approach), 0.0, 1.0)
    vec = {"readiness": readiness, "approach": approach, "warmth": warmth, "talk": talk}

    if episode is not None:
        tag, intensity = episode
        targets = STANCE_DELTA.get(tag)
        if targets:
            blend = min(1.0, intensity / STANCE_FULL_INTENSITY)
            for dim, target in targets.items():
                vec[dim] += blend * (target - vec[dim])

    bands = {
        "readiness": _band(vec["readiness"], BAND_SIGNED_LOW, BAND_SIGNED_HIGH),
        "approach": _band(vec["approach"], BAND_SIGNED_LOW, BAND_SIGNED_HIGH),
        "warmth": _band(vec["warmth"], BAND_UNIT_LOW, BAND_UNIT_HIGH),
        "talk": _band(vec["talk"], BAND_UNIT_LOW, BAND_UNIT_HIGH),
    }
    parts = [
        STANCE_LINES[(dim, bands[dim])]
        for dim in ("readiness", "warmth")
        if (dim, bands[dim]) in STANCE_LINES
    ]
    return {"vector": vec, "bands": bands, "line": STANCE_JOIN.join(parts)}


def readiness(state: Mapping[str, Any] | None) -> float:
    """BRIEF 627b: the stance's readiness, where `stance` stores it
    (`stance.vector.readiness`). The one reader every consumer of the gain's
    mood term goes through; 0.0 when the row or the field is missing."""
    vec = ((state or {}).get("stance") or {}).get("vector") or {}
    return as_float(vec.get("readiness"))


def _band(value: float, low: float, high: float) -> str:
    """Rule 63: low at or below `low`, high at or above `high`, else neutral."""
    if value <= low:
        return "low"
    if value >= high:
        return "high"
    return "neutral"


def name_mood(valence: float, arousal: float, bored: float = 0.0) -> dict[str, Any]:
    """BRIEF 848: THE ONE NAMING of a felt (valence, arousal), read by every
    namer: the grid's `label`, `energy` and `lean` (rules 66-69: the night
    band, the restless label, the 3x3 grid), the line's valence `word` and
    energy word (629's tenths), the `side` of rest, and the `tag` the line
    leans to and the voice takes (`core_tag`). Warm is `BAND_WARM_AT` and
    above, cold under `BAND_NEUTRAL_AT`, neutral between: both about `BASE_V`."""
    dv = valence - BASE_V
    side = "warm" if valence >= BAND_WARM_AT else "neutral" if valence >= BAND_NEUTRAL_AT \
        else "negative"
    energy = _energy(arousal)
    #: The line's valence word: the grid's own neutral word inside the band,
    #: then a word per tenth beyond it, on the ladder rule 69 splits by energy.
    if side == "neutral":
        word = LABEL_GRID[energy]["neutral"][0]
    else:
        step = 1 + int(math.floor((abs(dv) - NEUTRAL_HALF) / FEEL_V_STEP + 1e-9))
        if side == "negative":
            ladder = FEEL_SOUR_ACTIVE if arousal >= FEEL_SOUR_ACTIVE_AT else FEEL_SOUR_QUIET
        else:
            ladder = FEEL_BRIGHT_ACTIVE if arousal >= FEEL_BRIGHT_ACTIVE_AT \
                else FEEL_BRIGHT_QUIET
        word = ladder[min(max(step, 1), len(ladder) - 1)]
    band = int(math.floor(clamp(arousal, A_FLOOR, A_CEIL) / FEEL_A_STEP + 1e-9))
    energy_word = FEEL_ENERGY[min(band, len(FEEL_ENERGY) - 1)]
    #: The tag (BRIEF 629's `core_tag`, its split now about the band).
    if arousal < NIGHT_AROUSAL and abs(dv) <= LINE_LEAN_V_AT:
        tag = "sleepy"
    elif side == "negative":
        tag = "angry" if arousal >= FEEL_SOUR_ACTIVE_AT else "sad"
    elif side == "neutral":
        tag = "curious" if arousal >= ENERGY_QUIET_BELOW else "thinking"
    elif arousal > ENERGY_LIVELY_ABOVE:
        tag = "excited"
    else:
        tag = "happy" if arousal >= FEEL_BRIGHT_ACTIVE_AT else "affectionate"
    #: The grid's label and lean (rules 66-69).
    if arousal < NIGHT_AROUSAL:
        label, lean, grid_energy = ("drowsy" if valence >= DROWSY_V_AT else "weary"), \
            ["sleepy"], "winding down"
    elif bored >= BORED_LABEL_MIN and arousal <= RESTLESS_A_MAX and valence < RESTLESS_V_MAX:
        label, lean, grid_energy = "restless", ["thinking"], energy
    else:
        cell, leans = LABEL_GRID[energy][side]
        label, lean, grid_energy = cell, list(leans), energy
    return {"label": label, "energy": grid_energy, "lean": lean, "word": word,
            "energy_word": energy_word, "side": side, "tag": tag}


def label_grid(valence: float, arousal: float, bored: float = 0.0) -> dict[str, Any]:
    """Rules 66-69: the night band, the restless label, then the 3x3 grid
    (BRIEF 848: `name_mood`'s, its bands about the rest)."""
    named = name_mood(valence, arousal, bored)
    return {"label": named["label"], "energy": named["energy"], "lean": named["lean"]}


def _energy(arousal: float) -> str:
    if arousal < ENERGY_QUIET_BELOW:
        return "quiet"
    if arousal > ENERGY_LIVELY_ABOVE:
        return "lively"
    return "moderate"


def feel_words(valence: float, arousal: float) -> str:
    """BRIEF 629: the felt mood in words, a word per tenth of each scale
    (BRIEF 848: `name_mood`'s, the neutral word about the rest)."""
    named = name_mood(valence, arousal)
    return f"{named['word']}, {named['energy_word']}"


def mood_line(
    *,
    valence: float,
    arousal: float,
    lean: Sequence[str],
    why: str | None,
    episode: tuple[str, str | None] | None,
    label: str = "",
    energy: str = "",
    trend: str = "",
    cause: str = "",
) -> str:
    """Rule 70 (`mood.py:279-297`): the one line the blocks print.

    BRIEF 629: the felt mood in `feel_words` (with an episode, as what is
    underneath it), then the trend and its cause when the fast layer is
    moving. `label` and `energy` are the grid's, kept on the row for its
    other readers and no longer printed here: the finer words say more."""
    feel = feel_words(valence, arousal)
    if episode is not None:
        tag, nuance = episode
        line = f"Mood: {tag}"
        if nuance:
            line += f" — {nuance}"
        line += f"; underneath, {feel}"
    else:
        line = f"Mood: {feel}"
        if why:
            line += f" — {why}"
    if trend:
        line += f"; {trend}"
        if cause:
            line += (", after " if trend == TREND_SETTLING else ": ") + cause
    if episode is None and (
        abs(valence - BASE_V) > LINE_LEAN_V_AT
        or arousal > LINE_LEAN_A_AT
        or arousal < NIGHT_AROUSAL
    ) and lean:
        line += f" (leaning {lean[0]})"
    return line


def trend(state: Mapping[str, Any], now: float) -> str:
    """BRIEF 629: which way the fast layer is going, in words, or "".

    Away from the slow layer while the last push is fresh and went the way
    the fast layer lies; back toward it (`TREND_SETTLING`) otherwise. Read off
    the row as it stands: the caller decays the fast layer first."""
    fv = as_float(state.get("fast_valence"))
    fa = as_float(state.get("fast_arousal"))
    if abs(fv) < TREND_AT and abs(fa) < TREND_AT:
        return ""
    last = state.get("fast_last")
    last = last if isinstance(last, Mapping) else {}
    fresh = now - as_float(last.get("at"), -math.inf) <= TREND_FRESH_S
    ldv, lda = as_float(last.get("dv")), as_float(last.get("da"))
    if fresh and abs(fv) >= TREND_AT and ldv * fv > 0:
        if fv > 0:
            return TREND_BRIGHT
        return TREND_SOUR_ACTIVE if fa > 0 else TREND_SOUR_QUIET
    if fresh and abs(fv) < TREND_AT and lda * fa > 0:
        return TREND_KEYED if fa > 0 else TREND_WINDING
    return TREND_SETTLING


def cause_words(cause: str, t: float) -> str:
    """BRIEF 629: a trace's cause key `"<who>:<what>"` in words."""
    from .engagement import CAUSE_WORDS

    who, _, what = str(cause).partition(":")
    who = who.replace("_", " ").strip() or "someone"
    what = what.replace("_", " ").strip()
    #: BRIEF 944 (rider): engagement's own keys, in the words they always had.
    what = CAUSE_WORDS.get(what, what)
    if who == "self":
        #: BRIEF 637: the robot's own doing (`self:rested`) is its what alone.
        words = what or "itself"
    elif who in CAUSE_THINGS:
        words = f"{CAUSE_THINGS[who]} {what}".strip() if what else CAUSE_THINGS[who]
    elif what in EMOTION_TAGS:
        words = f"a {what} moment ({who})"
    elif what == "arrival":
        words = f"{_person(who)} arriving"
    else:
        words = f"{_person(who)} {what}".strip()
    if abs(t) >= CAUSE_AGAIN_AT:
        words += f", {CAUSE_AGAIN}"
    return words


def _person(who: str) -> str:
    return who if who == "someone" else " ".join(w[:1].upper() + w[1:] for w in who.split())


def live_causes(state: Mapping[str, Any], now: float) -> list[dict[str, Any]]:
    """BRIEF 629: every cause with a live trace at `now`, strongest first."""
    out = []
    for cause in (state.get("traces") or {}):
        t = trace_now(state, cause, now)
        if abs(t) >= TRACE_FLOOR:
            out.append({"cause": str(cause), "trace": round(t, 4),
                        "words": cause_words(str(cause), t)})
    out.sort(key=lambda c: -abs(c["trace"]))
    return out


def trend_cause(state: Mapping[str, Any], now: float) -> str:
    """BRIEF 629: the strongest live trace the way the fast layer lies, in
    words, or "" when none does."""
    fv = as_float(state.get("fast_valence"))
    fa = as_float(state.get("fast_arousal"))
    sign = fv if abs(fv) >= TREND_AT else fa
    for held in live_causes(state, now):
        if held["trace"] * sign > 0:
            return held["words"]
    return ""


def voice_mood(state: Mapping[str, Any] | None) -> tuple[str | None, float]:
    """BRIEF 629 (1): the felt mood as the voice takes it, `(tag, strength)`.

    The dominant episode at its intensity; or, when the felt valence is
    further from its rest than that, the grid's leaning tag at that distance
    in units of `VOICE_FULL_V`. `(None, 0.0)` when neither says anything."""
    state = state or {}
    valence = as_float(state.get("valence"), BASE_V)
    arousal = as_float(state.get("arousal"), CIRC_CENTER)
    episodes = state.get("episodes") if isinstance(state.get("episodes"), Mapping) else {}
    top = dominant(episodes)
    best: tuple[str | None, float] = (None, 0.0)
    if top is not None:
        best = (top, clamp(as_float(episodes[top].get("intensity")), 0.0, 1.0))
    core = clamp(abs(valence - BASE_V) / VOICE_FULL_V, 0.0, 1.0)
    if core > best[1]:
        best = (core_tag(valence, arousal), core)
    return best


def core_tag(valence: float, arousal: float) -> str:
    """BRIEF 629: the tag the felt valence and arousal lean to -- the line's
    "leaning" and the voice's colour when no episode says more. BRIEF 848:
    `name_mood`'s, so the voice, the line and the grid name one mood (inside
    the band about the rest it leans neither warm nor cold)."""
    return str(name_mood(valence, arousal)["tag"])


def summary(state: Mapping[str, Any] | None, now: float) -> dict[str, Any]:
    """BRIEF 629 (4): the console's mood view, read off the row at `now`: the
    slow, fast and felt layers (the fast decayed to `now` by `decay_fast`),
    the trend and the live causes. A copy: the row is not written."""
    held = dict(state or {})
    held["traces"] = dict(held.get("traces") or {})
    decay_fast(held, now)
    sv, sa = slow_layer(held)
    fv, fa = felt(held)
    return {
        "slow": {"valence": round(sv, 4), "arousal": round(sa, 4)},
        "fast": {"valence": round(as_float(held.get("fast_valence")), 4),
                 "arousal": round(as_float(held.get("fast_arousal")), 4)},
        "felt": {"valence": round(fv, 4), "arousal": round(fa, 4)},
        "trend": trend(held, now),
        "causes": live_causes(held, now),
        "line": str(held.get("mood_line") or ""),
    }


def arrival_preset(warmth: float | None) -> str:
    """Rule 27: which arrival preset a C1 warmth selects."""
    if warmth is None:
        return "unknown"
    if warmth >= ARRIVAL_WARM_AT:
        return "arrival_warm"
    if warmth <= ARRIVAL_COOL_AT:
        return "arrival_cool"
    return "arrival"


PRESET_NUDGES = {
    "arrival": N_ARRIVAL,
    "arrival_warm": N_ARRIVAL_WARM,
    "arrival_cool": N_ARRIVAL_COOL,
    "unknown": N_UNKNOWN,
    "departure": N_DEPARTURE,
}


# ------------------------------------------------------------------- state


def fresh_state(now: float, *, alone: bool, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """Rule 24 (`mood.py:610-630`): valence at `BASE_V`, arousal on the cosine."""
    return {
        "version": STATE_VERSION,
        "ts": now,
        "valence": BASE_V,
        "arousal": circadian(local_hour(now, tz)),
        "valence_baseline_offset": 0.0,
        "day_offset_v": 0.0,
        "day_offset_a": 0.0,
        "day_offset_why": "",
        "day_offset_at": None,
        "offset_updated_at": None,
        "why": "",
        #: BRIEF 627: the fast layer at rest and no trace. The slow layer's
        #: own keys are written by the first `publish_felt`; until then
        #: `valence`/`arousal` above are it (`slow_layer`).
        "fast_valence": 0.0,
        "fast_arousal": 0.0,
        "fast_at": now,
        "traces": {},
        "empty_since": now if alone else None,
        "presence_prev": [],
        "recent_nudges": [],
        "episodes": {},
        "suggested_emotion": "",
        "day_felt": {},
        "last_engaged_at": now,
        "last_track": None,
        "last_objects": None,
        "object_seen_at": {},
        "bored": 0.0,
        "frustration": 0.0,
        "drives": {},
        "drives_updated_at": None,
        #: Task 212: the night curve's divisor the `drives` above grew under.
        #: `None` until a drives row has been read, never 1.0, because "not
        #: measured" and "1x" are different facts (the three-zeros rule).
        "circadian_mult": None,
        #: Task 338: the growth need's two counts and its newest stamp, as the
        #: drives row published them. `None` until a drives row has been read,
        #: never `{}` -- "no drives row yet" and "a drives row saying the
        #: ledger is empty" are the two facts the trio exists to separate, and
        #: an empty dict would be a third spelling of one of them.
        "growth_sources": None,
        "stance": {"vector": dict(NEUTRAL_STANCE), "bands": {}, "line": ""},
        "label": "",
        "energy": "",
        "lean": [],
        "mood_line": "",
        "updated_at": now,
    }


def slow_return_decay(value: float, baseline: float, dt_min: float,
                      slow_return: float) -> float:
    """BRIEF 848 (2): the slow valence `dt_min` on, drawn to `baseline` by
    rule 13's half-life and a pull that grows with its distance (`c` =
    `slow_return`; 0 is `decay` exactly)."""
    if dt_min <= 0:
        return value
    e = math.pow(0.5, dt_min / HL_VALENCE_MIN)
    d = value - baseline
    return baseline + d * e / (1.0 + max(0.0, slow_return) * abs(d) * (1.0 - e))


def slow_return(store: StoreLike | None) -> float:
    """BRIEF 848 (2): the setting, live: the knob row's value inside its
    bounds, else `SLOW_RETURN`."""
    if store is None:
        return SLOW_RETURN
    try:
        row = store.get("knobs", SLOW_RETURN_KNOB)
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None or isinstance(value, bool):
            return SLOW_RETURN
        number = float(value)
        if not math.isfinite(number):
            return SLOW_RETURN
        return min(SLOW_RETURN_MAX, max(SLOW_RETURN_MIN, number))
    except Exception:  # noqa: BLE001 - a failed read returns by the default
        return SLOW_RETURN


def decay_state(state: dict[str, Any], now: float, *, vb: float, ab: float,
                slow_return: float = 0.0) -> dict[str, Any]:
    """Rule 13: valence, arousal and both offset layers decay on their own clocks.

    `dt` is minutes since `state.ts` -- the same `dt` for every layer, which is
    why a tick that never ran does not distort the stack. BRIEF 848 (2): the
    slow valence's return also grows with its distance (`slow_return_decay`);
    the tick hands the live setting in, and 0 here is rule 13 alone.
    """
    dt_min = max(0.0, (now - as_float(state.get("ts"), now)) / 60.0)
    sv, sa = slow_layer(state, ab=ab)
    state["slow_valence"] = clamp(slow_return_decay(sv, vb, dt_min, slow_return),
                                  V_FLOOR, V_CEIL)
    state["slow_arousal"] = clamp(decay(sa, ab, HL_AROUSAL_MIN, dt_min), A_FLOOR, A_CEIL)
    state["valence_baseline_offset"] = decay(
        as_float(state.get("valence_baseline_offset")), 0.0, HL_OFFSET_MIN, dt_min
    )
    state["day_offset_v"] = decay(
        as_float(state.get("day_offset_v")), 0.0, HL_DAY_OFFSET_MIN, dt_min
    )
    state["day_offset_a"] = decay(
        as_float(state.get("day_offset_a")), 0.0, HL_DAY_OFFSET_MIN, dt_min
    )
    state["ts"] = now
    #: BRIEF 627: the fast layer and its traces decay on their own clocks too
    #: (time passing, not a push), and the felt mood is republished.
    decay_fast(state, now)
    publish_felt(state)
    return state


def maybe_clear_why(state: dict[str, Any], vb: float, ab: float) -> None:
    """Rule 14: "clearing here would strip the explanation for a mood that's
    still visibly shifted". BRIEF 627: the SLOW layer's shift, which is what
    `why` (a nudge's reason) explains."""
    sv, sa = slow_layer(state, ab=0.0)
    if (
        abs(sv - vb) < WHY_CLEAR_V
        and abs(sa - ab) < WHY_CLEAR_A
        and abs(as_float(state.get("valence_baseline_offset"))) < WHY_CLEAR_OFFSET
        and abs(as_float(state.get("day_offset_v"))) < WHY_CLEAR_OFFSET
        and abs(as_float(state.get("day_offset_a"))) < WHY_CLEAR_OFFSET
    ):
        state["why"] = ""


def nudge(
    state: dict[str, Any],
    dv: float,
    da: float,
    *,
    now: float,
    vb: float,
    ab: float,
    reason: str = "",
    source: str = "",
    tz: str = DEFAULT_TZ,
) -> dict[str, Any]:
    """Rules 15-18: clamp, saturating add per channel, `why`, the ring, the day.

    The per-day accumulator is guarded by rule 18's REFLECTIVE-SOURCE FIREWALL:
    a reflective source moves the mood but never the day's felt valence.
    """
    dv = clamp(dv, -NUDGE_CAP, NUDGE_CAP)
    da = clamp(da, -NUDGE_CAP, NUDGE_CAP)
    #: BRIEF 627: the nudge and its saturation are the SLOW layer's; the felt
    #: mood over it is republished.
    sv, sa = slow_layer(state, ab=ab)
    state["slow_valence"] = soft_add(sv, dv, vb, V_FLOOR, V_CEIL)
    state["slow_arousal"] = soft_add(sa, da, ab, A_FLOOR, A_CEIL)
    #: BRIEF 847: what the slow layer took, which is what the day felt.
    applied_dv = state["slow_valence"] - sv
    applied_da = state["slow_arousal"] - sa
    publish_felt(state)
    if reason:
        state["why"] = truncate(reason, WHY_CHARS)
    nudges = list(state.get("recent_nudges") or [])
    nudges.append({"at": now, "dv": dv, "da": da, "reason": reason, "source": source})
    state["recent_nudges"] = nudges[-RECENT_NUDGES_MAX:]
    note_move(state, MOVE_NUDGE, now=now, source=source, dv=dv, da=da,
              applied_dv=applied_dv, applied_da=applied_da, reason=reason)

    day = local_date(now, tz)
    felt = dict(state.get("day_felt") or {})
    felt.setdefault(day, 0.0)
    if (source or "").split(":", 1)[0] not in REFLECTIVE_SOURCES:
        #: BRIEF 847: the APPLIED change, never the asked one: a nudge the
        #: saturating add absorbed near the ceiling is not banked as a day
        #: that felt good (846: `day_felt` sat at 1.0 every day).
        felt[day] = clamp(as_float(felt[day]) + applied_dv, -1.0, 1.0)
    for stale in sorted(felt)[:-DAY_FELT_DAYS]:
        felt.pop(stale, None)
    state["day_felt"] = felt
    return state


def day_dv(
    state: Mapping[str, Any], date: str, *, now: float, vb: float, tz: str = DEFAULT_TZ
) -> float:
    """Rule 20: the day's felt valence. "NEVER use today's valence for a past date"."""
    felt = state.get("day_felt") or {}
    if date in felt:
        return round(clamp(as_float(felt[date]), -1.0, 1.0), 3)
    if date != local_date(now, tz):
        return 0.0
    valence = as_float(state.get("valence"), BASE_V)
    return round(clamp((valence - clamp(vb, V_FLOOR, V_CEIL)) / DAY_DV_SCALE, -1.0, 1.0), 3)


def raise_episode(
    state: dict[str, Any],
    tag: str,
    intensity: float,
    *,
    now: float,
    nuance: str | None = None,
    source: str = "system",
    cause: str | None = None,
    feed_fast: bool = True,
    tz: str = DEFAULT_TZ,
) -> dict[str, Any]:
    """Rule 31: build an episode, keeping the old nuance when none is given.

    BRIEF 627: and the episode pushes the fast layer along its tag's direction
    by its intensity (`episode_push`), for `cause` -- by default
    `"<source>:<tag>"`, the faculty and the feeling, which is what every
    episode carries. `feed_fast=False` is the TICK's own appraisals (rules 38
    and 42-48 re-raise their episode every fifteen minutes; they are a
    standing state, not an event)."""
    if tag not in EMOTION_TAGS:
        return state
    episodes = dict(state.get("episodes") or {})
    cur = dict(episodes.get(tag) or {})
    episodes[tag] = {
        "intensity": build_intensity(as_float(cur.get("intensity")), intensity),
        "nuance": truncate(nuance, NUANCE_CHARS) if nuance else cur.get("nuance", ""),
        "source": source or "system",
        "at": now,
        RAISED_AT: now,  # BRIEF 919 (1): when it was felt, never re-stamped
    }
    state["episodes"] = episodes
    applied: Mapping[str, Any] | None = None
    if feed_fast:
        applied = episode_push(state, tag, intensity,
                               cause=cause or f"{source or 'system'}:{tag}", now=now, tz=tz)
    direction = EPISODE_DIRECTION.get(tag, (0.0, 0.0))
    k = FAST_EPISODE_GAIN * clamp(as_float(intensity), 0.0, 1.0) if feed_fast else 0.0
    note_move(state, MOVE_EPISODE, now=now, source=source or "system", tag=tag,
              intensity=intensity, dv=k * direction[0], da=k * direction[1],
              applied_dv=as_float((applied or {}).get("dv")),
              applied_da=as_float((applied or {}).get("da")),
              sign=_sign(direction[0], direction[1]),
              mult=None if applied is None else as_float(applied.get("mult"), 1.0))
    return state


def refresh_episode(
    state: dict[str, Any],
    tag: str,
    intensity: float,
    *,
    now: float,
    nuance: str | None = None,
    source: str = "system",
) -> dict[str, Any]:
    """BRIEF 703 (2): a feeling of something ALREADY felt -- a thought the
    subconscious's duplicate guard filed as a repeat -- refreshes its episode
    and pushes nothing: the episode is brought to `now` at the larger of what
    is left of it (rule 33's decay at its own source's half-life) and what the
    repeat brings. No build (rule 31), no fast-layer push (627), so a repeat
    neither deepens the feeling nor meets the momentum. With no live episode
    of the tag it starts one at `intensity`, still with no push."""
    if tag not in EMOTION_TAGS:
        return state
    episodes = dict(state.get("episodes") or {})
    cur = dict(episodes.get(tag) or {})
    left = 0.0
    if cur:
        dt_min = max(0.0, (now - as_float(cur.get("at"), now)) / 60.0)
        left = decay(as_float(cur.get("intensity")), 0.0,
                     episode_half_life(cur.get("source")), dt_min)
    episodes[tag] = {
        "intensity": max(left, clamp(as_float(intensity), 0.0, 1.0)),
        "nuance": truncate(nuance, NUANCE_CHARS) if nuance else cur.get("nuance", ""),
        "source": source or "system",
        "at": now,
        #: BRIEF 919 (1): a repeat is not an engagement: the episode keeps
        #: the instant it was raised, and only a new one starts its own.
        RAISED_AT: as_float(cur.get(RAISED_AT), as_float(cur.get("at"), now)) if cur else now,
    }
    state["episodes"] = episodes
    direction = EPISODE_DIRECTION.get(tag, (0.0, 0.0))
    note_move(state, MOVE_REFRESH, now=now, source=source or "system", tag=tag,
              intensity=intensity, dv=0.0, da=0.0, applied_dv=0.0, applied_da=0.0,
              sign=_sign(direction[0], direction[1]))
    return state


#: BRIEF 919 (1): the instant an episode was raised, beside its decay's `at`.
RAISED_AT = "raised_at"


def decay_episodes(state: dict[str, Any], now: float) -> dict[str, Any]:
    """Rule 33: each episode decays at its own source's half-life, then dies.

    BRIEF 370: and so does the SATISFACTION (`SATISFACTION_FIELD`), by the
    same arithmetic (`satisfaction_now`): its source's half-life, gone below
    `EPISODE_FLOOR`.
    """
    episodes = dict(state.get("episodes") or {})
    kept: dict[str, Any] = {}
    for tag, ep in episodes.items():
        at = as_float(ep.get("at"), now)
        dt_min = max(0.0, (now - at) / 60.0)
        intensity = decay(
            as_float(ep.get("intensity")), 0.0, episode_half_life(ep.get("source")), dt_min
        )
        if intensity >= EPISODE_FLOOR:
            #: BRIEF 919 (1): `at` is the decay's own clock and moves every
            #: tick; `RAISED_AT` is when it was felt and does not. A row
            #: written before 919 keeps the `at` it had before this decay.
            kept[tag] = {**ep, "intensity": intensity, "at": now,
                         RAISED_AT: as_float(ep.get(RAISED_AT), at)}
    state["episodes"] = kept
    held = state.get(SATISFACTION_FIELD)
    if isinstance(held, Mapping):
        left = satisfaction_now(held, now)
        if left >= EPISODE_FLOOR:
            state[SATISFACTION_FIELD] = {**held, "intensity": left, "at": now}
        else:
            state.pop(SATISFACTION_FIELD, None)
    return state


# ------------------------------------------- BRIEF 847: every move on the record

#: **BRIEF 847: WHAT 846 COULD NOT READ.** Every nudge and every episode
#: raised (arrival, object, music, standing appraisal, curiosity, goal, and
#: the brain's feelings) is noted on the row in hand under `MOVES_KEY` --
#: never saved there -- and its writer puts each on the record: the tick in
#: its `mood_history` row (`moves`), a writer between ticks as one
#: `MOVE_EVENT` ledger row each (`write_moves`). Source, sign and size, what
#: was asked and what the layer took.
MOVES_KEY = "_moves"
MOVE_EVENT = "mood.move"
MOVE_NUDGE = "nudge"
MOVE_EPISODE = "episode"
MOVE_REFRESH = "refresh"


def _sign(dv: float, da: float) -> int:
    lead = dv if dv != 0 else da
    return 1 if lead > 0 else -1 if lead < 0 else 0


def note_move(state: dict[str, Any], kind: str, *, now: float, source: str,
              dv: float, da: float, applied_dv: float, applied_da: float,
              tag: str = "", intensity: float | None = None, reason: str = "",
              sign: int | None = None, mult: float | None = None) -> None:
    """BRIEF 847: one move noted on the row in hand (not saved with it)."""
    move: dict[str, Any] = {
        "kind": kind, "at": round(float(now), 3), "source": str(source or ""),
        "sign": _sign(dv, da) if sign is None else int(sign),
        "size": round(math.hypot(dv, da), 4),
        "dv": round(dv, 4), "da": round(da, 4),
        "applied_dv": round(applied_dv, 4), "applied_da": round(applied_da, 4),
    }
    if tag:
        move["tag"] = tag
    if intensity is not None:
        move["intensity"] = round(as_float(intensity), 4)
    if reason:
        move["reason"] = truncate(reason, WHY_CHARS)
    if mult is not None:
        #: The trace's multiplier the push met (627; 1.0 for a first time).
        move["mult"] = round(mult, 4)
    held = state.get(MOVES_KEY)
    state[MOVES_KEY] = [*(held if isinstance(held, list) else []), move]


def take_moves(state: dict[str, Any]) -> list[dict[str, Any]]:
    """BRIEF 847: the moves noted on this row, taken off it (so they are
    never saved on the state row)."""
    held = state.pop(MOVES_KEY, None)
    return list(held) if isinstance(held, list) else []


def write_moves(store: StoreLike, moves: Sequence[Mapping[str, Any]], now: float, *,
                writer: str = WRITER) -> int:
    """BRIEF 847: each move as one `MOVE_EVENT` row on the mood's ledger."""
    for move in moves:
        append_ledger(store, LEDGER_SOURCE, {"event": MOVE_EVENT, "ts": now, **move},
                      writer=writer)
    return len(moves)


def save_with_moves(store: StoreLike, state: dict[str, Any], now: float) -> None:
    """BRIEF 847: a writer between ticks: the row saved without its moves,
    then the moves on the ledger (after the save, so a re-run writer that
    lost its save writes none)."""
    moves = take_moves(state)
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    write_moves(store, moves, now)


# ------------------------------------------- BRIEF 627: the two layers and the felt


def half_life_factor(dt_s: float, half_life_min: float) -> float:
    """What is left of a quantity `dt_s` seconds on, halving every
    `half_life_min` minutes. 1.0 for no elapsed time."""
    if dt_s <= 0 or half_life_min <= 0:
        return 1.0
    return math.pow(0.5, dt_s / 60.0 / half_life_min)


def _number_or(value: Any, fallback: Any) -> Any:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else fallback


def slow_layer(state: Mapping[str, Any], *, ab: float = CIRC_CENTER) -> tuple[float, float]:
    """BRIEF 627: the slow layer's (valence, arousal).

    A row with no `slow_valence` is a row whose fast layer has never moved (a
    fresh state, or a row written before 627), and there `valence` IS the
    slow layer: every writer of the fast layer writes the slow keys first
    (`publish_felt`)."""
    v = _number_or(state.get("slow_valence"), state.get("valence"))
    a = _number_or(state.get("slow_arousal"), state.get("arousal"))
    return as_float(v, BASE_V), as_float(a, ab)


def felt(state: Mapping[str, Any]) -> tuple[float, float]:
    """BRIEF 627: the FELT mood, slow plus fast, clamped to the scale. What the
    row's `valence` and `arousal` carry, so every reader gets it."""
    sv, sa = slow_layer(state)
    return (clamp(sv + as_float(state.get("fast_valence")), V_FLOOR, V_CEIL),
            clamp(sa + as_float(state.get("fast_arousal")), A_FLOOR, A_CEIL))


def publish_felt(state: dict[str, Any]) -> tuple[float, float]:
    """Write the slow layer to its own keys and the felt mood to `valence` and
    `arousal`. Every writer of either layer ends here.

    BRIEF 847: THE CAP IS WHERE THE STATE SATURATES. The fast layer is held to
    the room the slow layer leaves, both ways, so `slow + fast` IS the felt
    mood: nothing piles up behind the ceiling or the floor to be clipped, and
    a push the other way moves the felt value by its own size."""
    sv, sa = slow_layer(state)
    state["slow_valence"], state["slow_arousal"] = sv, sa
    state["fast_valence"] = clamp(as_float(state.get("fast_valence")),
                                  V_FLOOR - sv, V_CEIL - sv)
    state["fast_arousal"] = clamp(as_float(state.get("fast_arousal")),
                                  A_FLOOR - sa, A_CEIL - sa)
    state["valence"], state["arousal"] = felt(state)
    return state["valence"], state["arousal"]


def trace_now(state: Mapping[str, Any], cause: str, now: float) -> float:
    """BRIEF 627: the signed trace `cause` has left at `now` (negative: the
    way a dislike pushes), by its own half-life. 0.0 when it has none."""
    held = (state.get("traces") or {}).get(cause)
    if not isinstance(held, Mapping):
        return 0.0
    return as_float(held.get("t")) * half_life_factor(
        now - as_float(held.get("at"), now), HL_TRACE_MIN)


def decay_fast(state: dict[str, Any], now: float) -> dict[str, Any]:
    """BRIEF 627: the fast layer and every trace decayed to `now`, each on its
    own half-life; a trace under `TRACE_FLOOR` is gone. Time alone, no count."""
    at = as_float(state.get("fast_at"), now)
    dt = max(0.0, now - at)
    state["fast_valence"] = as_float(state.get("fast_valence")) * half_life_factor(
        dt, HL_FAST_VALENCE_MIN)
    state["fast_arousal"] = as_float(state.get("fast_arousal")) * half_life_factor(
        dt, HL_FAST_AROUSAL_MIN)
    kept: dict[str, Any] = {}
    for cause in (state.get("traces") or {}):
        left = trace_now(state, cause, now)
        if abs(left) >= TRACE_FLOOR:
            kept[cause] = {"t": left, "at": now}
    state["traces"] = kept
    state["fast_at"] = max(now, at)
    return state


def strength(dv: float, da: float) -> float:
    """A push's size in units of one `DISLIKE`: what it adds to its trace."""
    return math.hypot(dv, da) / TRACE_UNIT


def renew_trace(t: float, s: float, sign: float) -> float:
    """BRIEF 948: the signed trace after a push of strength `s >= 0` signed
    `sign`. The same way it saturates toward `TRACE_MAX` (each repeat adds
    less the nearer it is); the other way it is unwound by the whole `s`, and
    what is left past zero saturates the new way."""
    s = max(0.0, float(s))
    if t * sign >= 0.0:
        mag = TRACE_MAX - (TRACE_MAX - abs(t)) * math.exp(-s / TRACE_MAX)
        return sign * mag
    rest = s - abs(t)
    if rest <= 0.0:
        return t + sign * s
    return sign * TRACE_MAX * (1.0 - math.exp(-rest / TRACE_MAX))


def trace_mult(x: float) -> float:
    """BRIEF 948: the multiplier a push meets for its traces' weight `x`
    (`|own| + TRACE_CROSS_W * others`): `1 + x` for a small `x`, approaching
    `MULT_MAX` by its shape and never passing it."""
    span = MULT_MAX - 1.0
    return 1.0 + span * (1.0 - math.exp(-max(0.0, float(x)) / span))


def _room_add(cur: float, d: float, slow: float, lo: float, hi: float) -> float:
    """`cur + d`, held so `slow + fast` stays on the scale -- and never moved
    AGAINST `d` by that hold (a slow layer that moved since may have left the
    fast layer past the room; the push then adds nothing, it takes nothing)."""
    out = cur + d
    if d < 0:
        return max(out, min(cur, lo - slow))
    if d > 0:
        return min(out, max(cur, hi - slow))
    return cur


def raised_mult(mult: float, scale: float) -> float:
    """BRIEF 949 (design 3.3 (4)): the multiplier of a push that landed on a
    raised taste, `mult` times `scale` (`1 + g·L`), held under `MULT_MAX` by
    its shape: exactly `mult` at `scale` 1, about `mult · scale` while the
    extra is small, approaching `MULT_MAX` and never reaching it, so one
    exchange stays under `EXCHANGE_MOVE_MAX` whatever the taste."""
    extra = mult * (max(1.0, float(scale)) - 1.0)
    room = MULT_MAX - mult
    if extra <= 0.0 or room <= 0.0:
        return mult
    return mult + room * (1.0 - math.exp(-extra / room))


def push(state: dict[str, Any], dv: float, da: float, *, cause: str, now: float,
         tz: str = DEFAULT_TZ, scale: float = 1.0) -> dict[str, Any]:
    """BRIEF 627: one push of the FAST layer, for `cause`, with momentum.

    The cause is `"<who>:<what>"` -- the person (or the faculty, when none)
    and the kind of thing (a tag, an object, an act, a tone). Its trace is
    signed by the push's direction (valence, or arousal when valence is 0):

      * the same way (a repeat): the push is multiplied by
        `trace_mult(|trace| + TRACE_CROSS_W * (other causes' same-signed traces))`
        (BRIEF 948: about `1 + that` while small, approaching `MULT_MAX`)
        (decision 231: "it's mood shift should accellerate");
      * the other way: it is not a repeat and its own trace does not touch
        it -- BRIEF 847: it was SPENT on that trace first, so a dislike at the
        ceiling vanished into the likes that put it there; now it lands at
        `trace_mult(TRACE_CROSS_W * (other causes' same-signed traces))` its size;
      * either way the trace then moves by what LANDED (BRIEF 847, below).

    No `soft_add`: the fast layer does not saturate (rule 16 stays on the
    slow layer). It is clamped only to the room the slow layer leaves.
    BRIEF 847: the trace moves by what was APPLIED, so a push the ceiling or
    the floor absorbed banks nothing. Returns the multiplier as `mult`.
    Returns what was applied (`dv`, `da`) beside what was asked. Nothing here
    fires behaviour: the row's felt mood and its derived lines are rewritten
    (`derive`), which is colouring.
    """
    decay_fast(state, now)
    publish_felt(state)  # BRIEF 847: the room is measured on a held row
    cause = truncate(str(cause or "someone:something"), CAUSE_CHARS)
    s = strength(dv, da)
    sign = 1.0 if (dv > 0 or (dv == 0 and da > 0)) else -1.0
    traces = dict(state.get("traces") or {})
    t = trace_now(state, cause, now)
    own = abs(t) if t * sign > 0 else 0.0
    others = sum(abs(as_float(held.get("t"))) for key, held in traces.items()
                 if key != cause and as_float(held.get("t")) * sign > 0)
    mult = trace_mult(own + TRACE_CROSS_W * others)  # BRIEF 948: bounded by shape
    #: BRIEF 949: a push that landed on a raised taste, scaled by `1 + g·L`
    #: inside the same bound (`raised_mult`). The trace below is banked from
    #: the UNSCALED strength `s` times the share that landed, so the scaling
    #: and the repeat multiplier do not compound.
    applied_mult = raised_mult(mult, scale) if scale != 1.0 else mult
    applied_dv = applied_da = 0.0
    if s > 0:
        sv, sa = slow_layer(state)
        fv0 = as_float(state.get("fast_valence"))
        fa0 = as_float(state.get("fast_arousal"))
        state["fast_valence"] = _room_add(fv0, dv * applied_mult, sv, V_FLOOR, V_CEIL)
        state["fast_arousal"] = _room_add(fa0, da * applied_mult, sa, A_FLOOR, A_CEIL)
        applied_dv = state["fast_valence"] - fv0
        applied_da = state["fast_arousal"] - fa0
        #: BRIEF 847: the trace moves by the push's strength times the share
        #: of it that LANDED on its signing channel (valence, or arousal when
        #: valence is 0) -- all of it with room, none at the ceiling or the
        #: floor -- so a push the cap absorbed banks nothing, and a trace
        #: cannot grow while the state has no room its way.
        asked, took = ((dv * applied_mult, applied_dv) if dv != 0
                       else (da * applied_mult, applied_da))
        t = renew_trace(t, s * (min(1.0, abs(took / asked)) if asked else 0.0), sign)
    if abs(t) >= TRACE_FLOOR:
        traces[cause] = {"t": t, "at": now}
    else:
        traces.pop(cause, None)
    state["traces"] = traces
    #: BRIEF 629: what this push moved, for the line's trend (`trend`).
    state["fast_last"] = {"dv": applied_dv, "da": applied_da, "at": now, "cause": cause,
                          "mult": round(mult, 4)}
    derive(state, now, tz=tz)
    out = {"cause": cause, "dv": applied_dv, "da": applied_da, "trace": t,
           "asked_dv": dv, "asked_da": da, "mult": mult}
    if scale != 1.0:
        out.update(scale=float(scale), applied_mult=applied_mult)
    return out


def episode_push(state: dict[str, Any], tag: str, intensity: float, *, cause: str,
                 now: float, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """BRIEF 627: an episode raised moves the fast layer along its tag's
    direction by its intensity (`FAST_EPISODE_GAIN`)."""
    direction = EPISODE_DIRECTION.get(tag)
    if direction is None:
        return None
    k = FAST_EPISODE_GAIN * clamp(as_float(intensity), 0.0, 1.0)
    return push(state, k * direction[0], k * direction[1], cause=cause, now=now, tz=tz)


def derive(state: dict[str, Any], now: float, *, tz: str = DEFAULT_TZ,
           hour: float | None = None, bored: float | None = None,
           frust: float | None = None) -> dict[str, Any]:
    """The felt mood and everything read off it, in the order the consumers
    read them: rule 35's suggested emotion, rules 58-64's stance, rules 66-69's
    label, rule 70's line. The tick calls it with its own terms; an event
    between ticks (BRIEF 627) with the row's, so a reader never holds a line
    of one mood beside the numbers of another."""
    hour = local_hour(now, tz) if hour is None else hour
    bored = as_float(state.get("bored")) if bored is None else bored
    frust = as_float(state.get("frustration")) if frust is None else frust
    valence, arousal = publish_felt(state)
    episodes = state.get("episodes") or {}
    top = dominant(episodes)
    state["suggested_emotion"] = top or ""  # rule 35
    state["stance"] = stance(
        valence,
        arousal,
        hour=hour,
        bored=bored,
        frustration=frust,
        day_offset_a=as_float(state.get("day_offset_a")),
        episode=None if top is None else (top, as_float(episodes[top].get("intensity"))),
    )
    grid = label_grid(valence, arousal, bored)
    state.update(grid)
    moving = trend(state, now)
    state["mood_line"] = mood_line(
        valence=valence,
        arousal=arousal,
        lean=[core_tag(valence, arousal)],
        why=state.get("why"),
        episode=None if top is None else (top, episodes[top].get("nuance")),
        trend=moving,
        cause=trend_cause(state, now) if moving else "",
    )
    return state


@row_writer
def push_row(store: StoreLike, now: float, dv: float, da: float, *, cause: str,
             tz: str = DEFAULT_TZ) -> bool:
    """BRIEF 627: `push`, applied to the mood row at the event -- the entry a
    turn's end takes (628's appraisal: `DISLIKE`/`LIKE` scaled by how strongly,
    its cause `"<who>:<what he did>"`). False when the mood has no row."""
    state = read_state(store, STATE)
    if not state:
        return False
    push(state, dv, da, cause=cause, now=now, tz=tz)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return True


# ------------------------------------------- BRIEF 628: how an exchange landed

#: **BRIEF 628, decision 231: "if I do something it dislikes once, more or
#: less no change, but if I keep doing something it doesn't like it's mood
#: shift should accellerate".** After each exchange (his turn and the robot's
#: reply) ONE Tier B judgement of how it landed FOR THE ROBOT
#: (`brain.mind_loop.exchange_appraisal`): one of these three, how strongly,
#: the cause in a few words, at most one emotion tag. It is a judgement, not a
#: word list: nothing here reads his words.
LANDED_LIKED = "liked"
LANDED_DISLIKED = "disliked"
LANDED_NOTHING = "nothing"
LANDED = (LANDED_LIKED, LANDED_DISLIKED, LANDED_NOTHING)
#: How strongly, 0 to 2 (nothing, a little, clearly; planning's ruling).
#: Strength 1 IS 627's unit (`DISLIKE`, `LIKE`): one exchange of strength 1 is
#: "once, more or less no change"; strength 2 is two units on its trace at
#: once (a dislike: -0.12 fast valence). An answer above 2 is held at 2.
EXCHANGE_STRENGTH_MAX = 2
#: BRIEF 948: the most fast valence one exchange can move, approached and
#: never reached: strength 2 under `MULT_MAX`, 0.12 x 3 = 0.36.
EXCHANGE_MOVE_MAX = max(abs(LIKE[0]), abs(DISLIKE[0])) * EXCHANGE_STRENGTH_MAX * MULT_MAX
#: The episode an appraisal names is raised at this much per strength (0.2,
#: 0.4), under its own source, which takes the default half-life (`EPISODE_HL_MIN`).
EXCHANGE_EPISODE_PER_STRENGTH = 0.2
EXCHANGE_SOURCE = "exchange"


def exchange_push(landed: str, strength: int) -> tuple[float, float] | None:
    """BRIEF 628: the (dv, da) one appraisal pushes: `DISLIKE` or `LIKE` times
    its strength. None for an exchange that landed as nothing, which is the
    common case and moves nothing."""
    s = max(0, min(EXCHANGE_STRENGTH_MAX, int(strength)))
    if s <= 0 or landed not in (LANDED_LIKED, LANDED_DISLIKED):
        return None
    unit = DISLIKE if landed == LANDED_DISLIKED else LIKE
    return unit[0] * s, unit[1] * s


@row_writer
def exchange_row(store: StoreLike, now: float, *, landed: str, strength: int,
                 cause: str, feeling: str = "", nuance: str = "",
                 tz: str = DEFAULT_TZ, scale: float = 1.0) -> dict[str, Any] | None:
    """BRIEF 628: one appraisal applied to the mood row -- a `push` for its
    cause, so the same cause repeated meets the momentum, and the episode it
    names, if any, raised WITHOUT its own fast push (`feed_fast=False`): the
    appraisal is one push, not two. Returns what `push` applied; None when the
    exchange landed as nothing (no row is read or written) or the mood has no
    row."""
    dvda = exchange_push(landed, strength)
    if dvda is None:
        return None
    state = read_state(store, STATE)
    if not state:
        return None
    if feeling in EMOTION_TAGS:
        raise_episode(state, feeling, EXCHANGE_EPISODE_PER_STRENGTH * int(strength), now=now,
                      nuance=nuance or None, source=EXCHANGE_SOURCE, feed_fast=False, tz=tz)
    #: BRIEF 949: `scale` is `1 + g·L` when the exchange landed on a raised taste.
    applied = push(state, dvda[0], dvda[1], cause=cause, now=now, tz=tz, scale=scale)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return applied


# ------------------------------------------- BRIEF 848 (3): what pulls it down

#: **BRIEF 848 (3), Ryan: "lets do both".** 846: liked to disliked was 23 to 1
#: by push. Things the robot already RECORDS and felt nothing about, each a
#: push of the fast layer for a cause of its own (so a repeat meets 231's
#: momentum), each sized as its positive counterpart is, each a `mood.move`
#: row (`felt_row`):
#:
#: * its own line he left unanswered (`social.own_line.unanswered`): the
#:   mirror of an exchange that landed liked at strength 1 (`LIKE`);
#: * a dismissal that withdrew it (`social.dismissal`, `withdrew`): the same;
#: * a tool call that failed (a `tool_calls` row with an `error`, a read-only
#:   refusal excepted): the mirror of a resolved curiosity's `happy` 0.2 emote
#:   (`FAST_EPISODE_GAIN` x 0.2 = 0.03 of valence);
#: * a stretch awake with nobody is NOT a push: it is a slope on the arousal
#:   baseline (`alone_flat`, below), flatness that grows with the time alone.
UNANSWERED = DISLIKE
DISMISSED = DISLIKE
TOOL_FAILED = (-FAST_EPISODE_GAIN * 0.2, 0.0)
MOVE_PUSH = "push"

#: **BRIEF 849: TWO THINGS IT LIVES THROUGH AND RECORDED NOWHERE.** Each a
#: cause of its own under 231's momentum, on a `mood.move` row (`felt_row`),
#: sized as 848 sized a failed tool call (`TOOL_FAILED`, -0.03 of valence):
#: each is one of its own faculties failing it -- its thinking gone (an
#: `engine.down` spell opening), a reply of its own that never reached him
#: (`reply.lost`) -- not a slight from him, so not `DISLIKE`'s size, which
#: 848 kept for what HE did (left a line unanswered, sent it away).
#: `engine.up` closes the spell and pushes nothing.
ENGINE_DOWN = TOOL_FAILED
REPLY_LOST = TOOL_FAILED
ENGINE_DOWN_EVENT = "engine.down"
ENGINE_UP_EVENT = "engine.up"
REPLY_LOST_EVENT = "reply.lost"
#: `reply.lost`'s two reasons: the TTS or the engine failed (a lost line, an
#: offline line, an error), or its own line check withheld the line.
LOST_FAULT = "fault"
LOST_WITHHELD = "withheld"
REPLY_LOST_CAUSE = {LOST_FAULT: "self:a reply of mine was lost",
                    LOST_WITHHELD: "self:a reply of mine was held back"}


def engine_down_cause(tier: str) -> str:
    """BRIEF 849: the cause key of a tier's down spell."""
    tier = str(tier or "a").strip().lower() or "a"
    return "self:my thinking went offline" if tier == "a" else \
        f"self:my tier {tier} thinking went offline"


def felt_push(state: dict[str, Any], dv: float, da: float, *, now: float, source: str,
              cause: str, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 848 (3): one push for `cause` (627's momentum), noted as a move."""
    applied = push(state, dv, da, cause=cause, now=now, tz=tz)
    note_move(state, MOVE_PUSH, now=now, source=source, dv=dv, da=da,
              applied_dv=as_float(applied.get("dv")), applied_da=as_float(applied.get("da")),
              reason=cause, mult=as_float(applied.get("mult"), 1.0))
    return applied


@row_writer
def felt_row(store: StoreLike, now: float, dv: float, da: float, *, source: str,
             cause: str, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """BRIEF 848 (3): `felt_push` on the mood row, its move on the ledger.
    None when the mood has no row."""
    state = read_state(store, STATE)
    if not state:
        return None
    applied = felt_push(state, dv, da, now=now, source=source, cause=cause, tz=tz)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return applied


# ------------------------------------------------- BRIEF 637: how it woke

#: **BRIEF 637 (5), decision 238: "how it wakes shows".** Through 627's fast
#: layer and nothing else: one `push` at the wake, faded by the fast layer's
#: own half-lives (`HL_FAST_VALENCE_MIN` 10, `HL_FAST_AROUSAL_MIN` 12), told
#: by 629's line (trend and cause) and voice.
#:
#: SURFACING BY ITSELF with the sleep need spent: a small lift, a little under
#: one `LIKE` (strength 0.7), cause `self:rested`.
RESTED_LIFT = (0.04, 0.03)
RESTED_CAUSE = "self:rested"
#: WOKEN BY A TRIGGER OUT OF DEEP SLEEP: groggy -- energy down and a little
#: sour, cause `"<who>:woke it"`. Strength 1.37, kept under `CAUSE_AGAIN_AT`
#: so one wake does not read "again and again"; a second within the trace's
#: half-hour builds on it (627's momentum). The arousal half is under 0.043
#: after 12 minutes and under 0.022 after 24: "groggy for some minutes". A
#: wake out of a doze pushes nothing.
GROGGY_DIP = (-0.035, -0.085)
GROGGY_WHAT = "woke it"
WOKE_RESTED = "rested"
WOKE_GROGGY = "groggy"
#: A cause's who: a name, or `someone` (a diarizer tag is not a name).
_WHO_RE = re.compile(r"[a-z][a-z' -]{0,38}")


def woke_who(who: str | None) -> str:
    """The cause key's who for a wake: the lower-cased name, or `someone`."""
    key = str(who or "").strip().lower()
    if key.startswith("id:"):
        key = key[3:]
    if not key or key.startswith(("speaker", "anon", "tr:", "unknown")) \
            or not _WHO_RE.fullmatch(key):
        return "someone"
    return re.sub(r"[^a-z0-9]+", "_", key).strip("_") or "someone"


def woke_push(how: str, who: str | None = None) -> tuple[float, float, str] | None:
    """BRIEF 637: (dv, da, cause) a wake pushes, or None for one that does not
    show (a doze, or an unknown how)."""
    if how == WOKE_RESTED:
        return RESTED_LIFT[0], RESTED_LIFT[1], RESTED_CAUSE
    if how == WOKE_GROGGY:
        return GROGGY_DIP[0], GROGGY_DIP[1], f"{woke_who(who)}:{GROGGY_WHAT}"
    return None


@row_writer
def woke_row(store: StoreLike, now: float, *, how: str, who: str | None = None,
             tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """BRIEF 637: how the robot woke, applied to the mood row as one fast push.
    Returns what `push` applied; None for a wake that does not show or a mood
    with no row."""
    got = woke_push(how, who)
    if got is None:
        return None
    state = read_state(store, STATE)
    if not state:
        return None
    applied = push(state, got[0], got[1], cause=got[2], now=now, tz=tz)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return applied


# ------------------------------------------------- BRIEF 370: the satisfaction

#: **BRIEF 370, decision 144: "then that accomplishment could linger with it's
#: own satisfaction ... until downward pressure on the satisfaction causes it to
#: fade naturally".** ONE more affect quantity beside the episodes, and NOT an
#: episode tag: `EMOTION_TAGS` is the output's closed set of eleven (rule 30,
#: pinned equal to the body's), and a twelfth would be an expression the face
#: has no spec for. It has NO timer and no half-life of its own: it decays in
#: `decay_episodes` at `episode_half_life(SATISFACTION_SOURCE)` -- the goals
#: faculty's own entry in rule 32's table, 35 minutes -- and is gone below
#: `EPISODE_FLOOR`, exactly as its siblings are. While it stands it counts as
#: engagement (`engaged_recently`), so the stimulation need stays eased for as
#: long as the feeling does and not by a clock.
SATISFACTION_FIELD = "satisfaction"
SATISFACTION_SOURCE = "goals"
#: What finishing something it set out to do raises it to (rule 31's build).
SATISFACTION_AT = 1.0
#: The longest piece of the finished thing the mood row keeps for the Self
#: block. The whole piece is the `mind.made` row's.
SATISFACTION_TEXT_CHARS = 1600


def satisfaction_now(held: Mapping[str, Any] | None, now: float) -> float:
    """The satisfaction's intensity at `now`, by rule 33's own decay. 0.0 absent."""
    if not isinstance(held, Mapping):
        return 0.0
    at = as_float(held.get("at"), now)
    dt_min = max(0.0, (now - at) / 60.0)
    return decay(as_float(held.get("intensity")), 0.0,
                 episode_half_life(held.get("source") or SATISFACTION_SOURCE), dt_min)


@row_writer
def satisfy(store: StoreLike, now: float, *, what: str, goal_id: str, text: str,
            made_ref: Any = None, tag: str = "excited", intensity: float = 0.6,
            sources: Sequence[str] = (), to: float = SATISFACTION_AT,
            nuance: str = "", effort: Mapping[str, Any] | None = None) -> bool:
    """BRIEF 370: finishing something it set out to do. ONE emotion episode
    (rule 31's `raise_episode`, the goals faculty's own done emote) and the
    satisfaction raised beside it. False when the mood has no row (the
    `discharge_engagement` rule: this never invents the mood's row).

    BRIEF 914 (b): a project's close builds it `to` its effort's weight
    (`mind.projects.effort`, never above `SATISFACTION_AT`), with the
    effort beside it; every other caller builds to 370's full 1.0."""
    state = read_state(store, STATE)
    if not state:
        return False
    raise_episode(state, tag, intensity, now=now, nuance=nuance or f"finished {what}",
                  source=SATISFACTION_SOURCE)
    cur = satisfaction_now(state.get(SATISFACTION_FIELD), now)
    state[SATISFACTION_FIELD] = {
        "intensity": build_intensity(cur, min(float(to), SATISFACTION_AT)),
        "at": now,
        "source": SATISFACTION_SOURCE,
        "finished_at": now,
        "what": truncate(what, 160),
        "goal_id": str(goal_id),
        "made_ref": made_ref,
        "text": truncate(str(text or ""), SATISFACTION_TEXT_CHARS),
    }
    if sources:
        #: BRIEF 372: where a research goal learned it -- names/URLs only,
        #: already bounded by `goals.self_sources`; never the page.
        state[SATISFACTION_FIELD]["sources"] = [str(s) for s in sources]
    if effort:
        state[SATISFACTION_FIELD]["effort"] = dict(effort)
    mark_engaged(state, now)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return True


# ------------------------------------------------ BRIEF 919: relief by share

#: **BRIEF 919 (2): RELIEF BY SHARE, NEVER A FULL RESET.** Each act the robot
#: does alone eases its needs by a SHARE sized by what the act yielded, in
#: each need's own units (the level falls by the share, never below zero and
#: never backwards). No act here zeroes a need from full: only his exchange
#: clears connection (`drives.social_level` walks from his turn), and nothing
#: else clears anything. A new act kind (928's exploring) adds its own row and
#: calls `relieve` with its own yield; nothing else changes.
#:
#: `stimulation` eases `drives.restless_level` by moving `last_engaged_at`;
#: `growth` eases `drives.competence_level` by moving `GROWTH_AT_FIELD`;
#: `connection` eases `drives.social_level` by a share of what it reads while
#: the work's ease lasts (`connection_eased`).
class Share(NamedTuple):
    stimulation: float
    growth: float
    connection: float
    reason: str


ACT_MULL = "mull"
ACT_GOAL_STEP = "goal_step"
ACT_PROJECT_STEP = "project_step"
ACT_PROJECT_STAGE = "project_stage"
ACT_PROJECT = "project"
ACT_ACTIVITY = "activity"
#: BRIEF 928 (d): an exploring read outward from its own ground.
ACT_EXPLORE = "explore"
YIELD_KEPT = "kept"
YIELD_WROTE = "wrote"
YIELD_DONE = "done"
YIELD_DRY = "dry"
YIELD_PLAYED = "played"
YIELD_STARTED = "started"
YIELD_DOZED = "dozed"

RELIEF_SHARES: Mapping[str, Mapping[str, Share]] = {
    ACT_MULL: {
        YIELD_KEPT: Share(0.45, 0.15, 0.06,
                          "a pass that filed a sourced finding: it looked and kept something"),
        YIELD_WROTE: Share(0.35, 0.0, 0.04,
                           "a pass that wrote a line or an effect: thinking came to something"),
        YIELD_DRY: Share(0.1, 0.0, 0.0,
                         "a pass that wrote nothing: it passed the time and little more"),
    },
    ACT_GOAL_STEP: {
        #: the goal's steps before the last and its finish sum to 1.0 on a
        #: three-step plan (370's whole goal, never more), each by its yield
        YIELD_KEPT: Share(0.3, 0.3, 0.06,
                          "a goal's reading step that kept a finding: work with something to show"),
        YIELD_WROTE: Share(0.2, 0.2, 0.04,
                           "a goal's step written: the goal moved by one of its steps"),
        YIELD_DONE: Share(0.6, 0.6, 0.06,
                          "a goal finished: the largest easing a goal gives (370)"),
    },
    ACT_PROJECT_STEP: {
        YIELD_KEPT: Share(0.4, 0.3, 0.06,
                          "a project's reading that kept its finding as the stage's work"),
        YIELD_WROTE: Share(0.35, 0.25, 0.05,
                           "a project step that added to the work: its work moved"),
        YIELD_DRY: Share(0.08, 0.03, 0.0,
                         "a project step that wrote or found nothing: it tried, little more"),
    },
    ACT_PROJECT_STAGE: {
        YIELD_DONE: Share(0.5, 0.5, 0.06,
                          "a stage judged done against its own end: a real step of the plan"),
    },
    ACT_PROJECT: {
        YIELD_DONE: Share(0.7, 0.8, 0.08,
                          "a project finished, the piece made: growth eased most of all"),
    },
    ACT_ACTIVITY: {
        YIELD_PLAYED: Share(0.3, 0.0, 0.03,
                            "its own music sounding: something to listen to, not something made"),
        YIELD_STARTED: Share(0.1, 0.0, 0.0,
                             "a reading begun: the pass it starts carries its own yield"),
        YIELD_DOZED: Share(0.1, 0.0, 0.0,
                           "a doze: rest passes time, it does not feed the mind"),
        YIELD_DRY: Share(0.05, 0.0, 0.0, "an activity that gave nothing"),
    },
    ACT_EXPLORE: {
        YIELD_KEPT: Share(0.45, 0.25, 0.06,
                          "an exploring read that found something of its own: "
                          "boredom and growth eased by its share"),
        YIELD_WROTE: Share(0.3, 0.05, 0.03,
                           "an exploring read that came to a thought or a question"),
        YIELD_DRY: Share(0.08, 0.0, 0.0,
                         "an exploring read that found nothing: little"),
    },
}
#: An act or yield not in the table eases nothing: a share is written down
#: with its reason or it is not given.
NO_SHARE = Share(0.0, 0.0, 0.0, "not in the table: no share")

#: BRIEF 919 (2): the growth need's anchor on this row. `drives.read_growth`
#: reads it in place of the goals' `last_progressed` stamps once it exists,
#: so a step that stamps its goal no longer sends growth to zero; only
#: `relieve` moves it, by the act's share.
GROWTH_AT_FIELD = "growth_at"
#: BRIEF 919 (3): solo work's ease of the connection need:
#: `{eased, at, since}`. `since` is his last exchange when it was eased; a
#: newer exchange cleared the need itself and the ease is moot.
CONNECTION_EASE_FIELD = "connection_eased"
#: The most solo work can ease connection while it lasts: a share of the
#: level, never all of it -- only an exchange clears it (decision 219).
CONNECTION_EASE_CAP = 0.35
#: "while it lasts": the ease halves every hour after the work.
CONNECTION_EASE_HL_S = 3600.0


def relief_share(act: str, yielded: str) -> Share:
    """BRIEF 919: the act's share for what it yielded, `NO_SHARE` if unlisted."""
    return (RELIEF_SHARES.get(str(act)) or {}).get(str(yielded), NO_SHARE)


def connection_eased(state: Mapping[str, Any] | None, now: float,
                     last_exchange_ts: float = 0.0) -> float:
    """BRIEF 919 (3): the share of the connection need solo work eases at
    `now`: halving every `CONNECTION_EASE_HL_S`, 0.0 once he has spoken since."""
    held = (state or {}).get(CONNECTION_EASE_FIELD)
    if not isinstance(held, Mapping):
        return 0.0
    if as_float(held.get("since")) < float(last_exchange_ts or 0.0):
        return 0.0
    age = max(0.0, float(now) - as_float(held.get("at"), now))
    left = as_float(held.get("eased")) * 0.5 ** (age / CONNECTION_EASE_HL_S)
    return round(clamp(left, 0.0, CONNECTION_EASE_CAP), 4)


def _need_curve(store: StoreLike) -> tuple[bool, str]:
    """The night curve the drives row's levels grew under (`circadian`, `tz`
    on `state.mind.drives`, written by `residents.drives_tick`), so an easing
    reads the level the need actually has. Absent: off, the default zone."""
    row = read_state(store, "mind.drives") or {}
    return bool(row.get("circadian")), str(row.get("tz") or DEFAULT_TZ)


def _anchor_at(level_of: Callable[[float], float], lo: float, hi: float,
               target: float) -> float:
    """The EARLIEST anchor in [lo, hi] whose level is at or below `target`;
    `level_of` falls as the anchor moves forward. Bisection, so the night
    curve's integral needs no inverse."""
    if level_of(lo) <= target:
        return lo
    for _ in range(48):
        mid = (lo + hi) / 2.0
        if level_of(mid) <= target:
            hi = mid
        else:
            lo = mid
    return hi


def _ease_stimulation(state: dict[str, Any], now: float, share: float, *,
                      circadian: bool, tz: str) -> float:
    from .drives import restless_level

    anchor = min(now, as_float(state.get("last_engaged_at"), now))

    def level_of(at: float) -> float:
        return restless_level(at, now, tz=tz, circadian=circadian)

    level = level_of(anchor)
    target = max(0.0, level - max(0.0, float(share)))
    moved = _anchor_at(level_of, anchor, now, target) if share > 0 else anchor
    state["last_engaged_at"] = moved
    return round(level - level_of(moved), 4)


def _ease_growth(store: StoreLike, state: dict[str, Any], now: float, share: float) -> float:
    from .drives import COMPETENCE_FULL_DAYS, competence_level, read_growth

    held = epoch(state.get(GROWTH_AT_FIELD))
    if held is None:
        #: The first easing after 919 starts from the stamps the need read
        #: until now -- the ones before this instant, because the act being
        #: eased has just stamped its own goal (`last_progressed`).
        stamps = [t for t in read_growth(store, legacy=True).timestamps if t < now - 1.0]
        level = competence_level(stamps, now)
        held = now - level * COMPETENCE_FULL_DAYS * 86400.0 if stamps else None
    if held is None:
        return 0.0
    held = min(float(now), float(held))
    level = competence_level([held], now)
    target = max(0.0, level - max(0.0, float(share)))
    moved = max(held, now - target * COMPETENCE_FULL_DAYS * 86400.0)
    state[GROWTH_AT_FIELD] = moved
    return round(level - competence_level([moved], now), 4)


def _ease_connection(store: StoreLike, state: dict[str, Any], now: float,
                     share: float) -> float:
    from .drives import read_last_exchange_ts

    if share <= 0:
        return connection_eased(state, now, read_last_exchange_ts(store))
    since = read_last_exchange_ts(store)
    eased = min(CONNECTION_EASE_CAP, connection_eased(state, now, since) + float(share))
    state[CONNECTION_EASE_FIELD] = {"eased": round(eased, 4), "at": now, "since": since}
    return round(eased, 4)


@row_writer
def relieve(store: StoreLike, now: float, act: str, yielded: str) -> dict[str, Any] | None:
    """BRIEF 919: ease each need by the act's share for what it yielded
    (`RELIEF_SHARES`). Returns how far stimulation and growth fell and the
    connection ease now standing, with the act, yield and reason; None when
    the mood has no row (the `discharge_engagement` rule: never invent it)."""
    state = read_state(store, STATE)
    if not state:
        return None
    share = relief_share(act, yielded)
    circadian, tz = _need_curve(store)
    out = {"act": str(act), "yield": str(yielded), "reason": share.reason,
           "stimulation": _ease_stimulation(state, now, share.stimulation,
                                            circadian=circadian, tz=tz),
           "growth": _ease_growth(store, state, now, share.growth),
           "connection": _ease_connection(store, state, now, share.connection)}
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return out


@row_writer
def ease_engagement(store: StoreLike, now: float, relief: float) -> float | None:
    """BRIEF 370: ease the stimulation need by `relief`, in the need's own units.

    The need is `drives.restless_level`'s ramp from `last_engaged_at`, so
    easing it is moving that anchor forward -- by exactly as much as lowers
    the level by `relief`, never further than the least move that reaches
    zero, and never backwards. BRIEF 919: the level read is the one the need
    actually has, with the night curve the drives row grew under. Returns how
    much the level fell, or None when the mood has no row to move.
    """
    state = read_state(store, STATE)
    if not state:
        return None
    circadian, tz = _need_curve(store)
    fell = _ease_stimulation(state, now, float(relief), circadian=circadian, tz=tz)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return fell


def engaged_recently(state: Mapping[str, Any], now: float) -> bool:
    """Rule 40: what counts as engagement, and what pointedly does not."""
    #: BRIEF 370: a satisfaction that still stands is engagement.
    if satisfaction_now(state.get(SATISFACTION_FIELD), now) >= EPISODE_FLOOR:
        return True
    for tag, ep in (state.get("episodes") or {}).items():
        del tag
        source = str(ep.get("source") or "")
        if source.startswith("appraise") or source in {"boredom", "tick", "system"}:
            continue
        #: BRIEF 919 (1): fresh by when it was RAISED. `at` is re-stamped by
        #: every decay (`decay_episodes`), so reading it made a subconscious,
        #: inner-life or object episode that was merely still decaying reset
        #: the anchor each tick, and boredom never built by day (5.2).
        if now - as_float(ep.get(RAISED_AT), as_float(ep.get("at"), 0.0)) < ENGAGE_FRESH_S:
            return True
    for entry in list(state.get("recent_nudges") or [])[-ENGAGE_NUDGE_LOOKBACK:]:
        source = str(entry.get("source") or "")
        if source in NON_ENGAGING_NUDGE_SOURCES:
            continue
        if now - as_float(entry.get("at"), 0.0) < ENGAGE_FRESH_S:
            return True
    return False


def mark_engaged(state: dict[str, Any], now: float) -> dict[str, Any]:
    """Rule 41: the `mark-engaged` op, and nothing else.

    Its docstring is the reason it is a brain tool in the port: "boredom (which
    only resets on emitting events) would never be relieved by the quiet
    self-directed work it triggers".
    """
    state["last_engaged_at"] = now
    return state


@row_writer
def discharge_engagement(store: StoreLike, now: float) -> bool:
    """Move the engagement anchor because the robot just did quiet work (202).

    **THIS IS RULE 41's OP FINALLY GIVEN A CALLER.** `mark_engaged` has existed
    since the port with no production caller anywhere in `brain/` or `mind/`
    (one test, `test_mind_mood.py`), which is the declared-and-unwired shape
    this repo keeps paying for -- and its own docstring names the exact fault
    it was written against: "boredom ... would never be relieved by the quiet
    self-directed work it triggers". The inner life's pass IS that work, and
    before 202 nothing told the need it had been met, so a robot that had just
    spent two minutes thinking was exactly as restless afterwards.

    `last_engaged_at` is what `restless_level` ramps from, so moving it is the
    discharge: the want that bought the pass is smaller the moment the pass
    lands, without a counter anywhere (RYAN-DECISIONS 83).

    **A MISSING STATE ROW IS `False`, NOT A FRESH ONE.** Building a mood state
    here would have this faculty inventing the mood's whole row -- fifteen
    fields it knows nothing about -- as a side effect of thinking; the mood
    tick owns that, and a box whose mood has never ticked has no anchor to
    move and no ramp reading from one either.
    """
    state = read_state(store, STATE)
    if not state:
        return False
    mark_engaged(state, now)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return True


# ------------------------------------------- BRIEF 626: 5.1's two hooks, on the row


def _row_baselines(state: Mapping[str, Any], now: float, tz: str) -> tuple[float, float]:
    """The two baselines a nudge between ticks saturates toward.

    The valence baseline is the one the last tick derived and published
    (`valence_baseline`, task 324: one reading, its own `alone` included); a
    row written before 324 has none, and rule 9 is re-read from the row's own
    stored terms. The arousal baseline is rule 10 at this instant's hour.
    """
    bored = as_float(state.get("bored"))
    frust = as_float(state.get("frustration"))
    stored = state.get("valence_baseline")
    vb = as_float(stored) if isinstance(stored, int | float) else valence_baseline(
        bored=bored, frustration=frust,
        offset=as_float(state.get("valence_baseline_offset")),
        day_offset_v=as_float(state.get("day_offset_v")))
    ab = arousal_baseline(local_hour(now, tz), bored=bored, frustration=frust,
                          day_offset_a=as_float(state.get("day_offset_a")),
                          alone_min=minutes_alone(state, now, tz))  # BRIEF 848 (3)
    return vb, ab


@row_writer
def nudge_row(store: StoreLike, now: float, dv: float, da: float, *, reason: str = "",
              source: str = "", tz: str = DEFAULT_TZ) -> bool:
    """BRIEF 626: rules 15-18's `nudge`, applied to the mood row between ticks.

    False when the mood has no row (the `discharge_engagement` rule: a faculty
    never invents the mood's row)."""
    state = read_state(store, STATE)
    if not state:
        return False
    vb, ab = _row_baselines(state, now, tz)
    nudge(state, dv, da, now=now, vb=vb, ab=ab, reason=reason, source=source, tz=tz)
    derive(state, now, tz=tz)  # BRIEF 627: the felt mood's lines with it
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return True


@row_writer
def emote_row(store: StoreLike, now: float, tag: str, intensity: float, *,
              nuance: str | None = None, source: str = "system",
              tz: str = DEFAULT_TZ) -> bool:
    """BRIEF 626: rule 31's `raise_episode`, applied to the mood row. False
    when the mood has no row."""
    state = read_state(store, STATE)
    if not state:
        return False
    raise_episode(state, tag, intensity, now=now, nuance=nuance, source=source, tz=tz)
    state["updated_at"] = now
    save_with_moves(store, state, now)  # BRIEF 552, 847
    return True


def nudge_hook(store: StoreLike, *, now: float, source: str,
               tz: str = DEFAULT_TZ) -> Callable[[float, float, str], bool]:
    """BRIEF 626: section 5.1's first shared hook as the callable the faculties
    take (`curiosity.resolve(mood=)`, `goals.archive_closed(mood=)`): called
    `(dv, da, reason)`, it nudges the mood row by exactly that.

    A faculty calls it inside its own guarded run (BRIEF 552), where a moved
    row runs the writer again from its read; each call is therefore made
    `once`, keyed by its reason and its place in this hook's calls. The hook
    is built afresh by each run, so a re-run's calls meet the first run's keys
    and nudge nothing twice, while two resolves in one run (two reasons) are
    two nudges.
    """
    calls: list[int] = []

    def hook(dv: float, da: float, reason: str = "") -> bool:
        calls.append(len(calls))
        return bool(once(("mood.nudge_hook", source, reason, calls[-1]), lambda: nudge_row(
            store, now, dv, da, reason=reason, source=source, tz=tz)))

    return hook


def emote_hook(store: StoreLike, *, now: float, source: str,
               nuance: str | None = None) -> Callable[[str, float], bool]:
    """BRIEF 626: section 5.1's second shared hook, the emote: called
    `(tag, strength)`, it raises that episode on the mood row. Made `once` per
    call for `nudge_hook`'s reason."""
    calls: list[int] = []

    def hook(tag: str, strength: float) -> bool:
        calls.append(len(calls))
        return bool(once(("mood.emote_hook", source, nuance, tag, calls[-1]), lambda: emote_row(
            store, now, tag, strength, nuance=nuance, source=source)))

    return hook


# -------------------------------------------------------------- appraisals


@dataclass(frozen=True)
class Person:
    """One row of what `people.json` held, for the appraisals that read it."""

    display: str = ""
    warmth: float = 0.0
    cadence_days: float = 0.0
    last_seen: float | None = None
    identity_state: str = ""


@dataclass(frozen=True)
class Goal:
    title: str = ""
    last_progressed: float | None = None


@dataclass(frozen=True)
class Episode:
    """One appraisal's verdict: raise `tag` to `intensity` with `nuance`."""

    tag: str
    intensity: float
    nuance: str
    source: str


@dataclass
class MoodInputs:
    """Everything outside `state.mind.mood` that a tick reads.

    Split out so the rules are pure functions of it: `read_inputs` gathers what
    this box can see today, a test hands a table row in, and Phase 4's
    perception fills the fields that are `None` until it lands.
    """

    #: Known identities in the room, or None when the room is not observable
    #: (rule 28's "unknown tracks excluded" is applied by the reader).
    present: tuple[str, ...] | None = None
    #: Unknown (unidentified) tracks. Rule 12: "an unknown visitor still means
    #: you're not alone".
    unknowns: int = 0
    #: Object classes in the room, or None when `room_now` is stale (rule 49).
    objects: tuple[str, ...] | None = None
    #: `artist|title` of the current track, or None (rule 50).
    track: str | None = None
    #: The label the track resolves against in taste: "artist — title" (rule 51,
    #: discrepancy 8).
    track_label: str | None = None
    #: `taste.resolve` (rule 53's `interest_charge`, the kinds argument dropped).
    charge: Callable[[str], float] = lambda key: 0.0
    #: BRIEF 947b: `(object floor, music floor, hold per want)` on `charge`'s
    #: value (rules 52 and 51): `OBJECT_MIN_CHARGE`, `MUSIC_MIN_CHARGE` and
    #: the hold `OBJECT_W` until the depth apply, then `taste.floors`'s
    #: (`taste_floors`; None is today's).
    floors: tuple[float, float, float | None] | None = None
    people: Mapping[str, Person] = field(default_factory=dict)
    focus_goal: Goal | None = None
    curiosity_salience: float = 0.0
    curiosity_question: str = ""
    drives: Mapping[str, float] | None = None
    #: **THE MULTIPLIER THOSE `drives` GREW UNDER** (task 212). Read through
    #: from `state.mind.drives.circadian_mult`, where `residents.drives_tick`
    #: writes it, rather than recomputed at this tick's clock -- the mood tick
    #: runs every 900 s and the drives tick every 600 s, so a recomputed value
    #: would be a different instant's multiplier sitting beside those levels.
    #: `None` means the drives row carried none (a store written before 212),
    #: which `integrate` leaves off the state rather than filling with 1.0: a
    #: pre-212 row and a 1x row are different facts.
    circadian_mult: float | None = None
    #: **WHAT THE GROWTH NEED WAS READ FROM** (task 338). Read through from
    #: `state.mind.drives.growth_sources`, where `residents.drives_tick`
    #: writes it, for `circadian_mult`'s reason one line up: the trio and the
    #: `competence` level beside it are ONE reading of the store, and
    #: recomputing the counts at the mood tick's own clock (900 s against the
    #: drives tick's 600 s) would put a different instant's denominator beside
    #: those levels. `None` means the drives row carried none -- a store
    #: written before 338, or a tick before the first drives tick -- which
    #: `integrate` leaves off the state rather than filling with zeros: an
    #: unmeasured read and a measured `{goals: 0, curiosities: 0}` are the two
    #: facts this field exists to keep apart.
    growth_sources: Mapping[str, Any] | None = None


def standing_appraisal(
    state: Mapping[str, Any], inputs: MoodInputs, now: float, *, tz: str = DEFAULT_TZ
) -> Episode | None:
    """Rules 42-48: one episode per tick, first match wins, in source order."""
    hour = local_hour(now, tz)
    present = tuple(inputs.present or ())
    anyone = bool(present) or inputs.unknowns > 0

    # 42: a cool known person in the room.
    for name in present:
        person = inputs.people.get(name)
        if person is not None and person.warmth < COOL_WARMTH_BELOW:
            return Episode(
                "focused",
                0.2,
                f"a little reserved around {person.display or name}",
                "appraise:cool",
            )

    goal = inputs.focus_goal
    if goal is not None and goal.last_progressed is not None:
        days = (now - goal.last_progressed) / 86400.0
        # 43: someone here and the goal is fresh.
        if anyone and days < GOAL_FRESH_DAYS:
            return Episode("focused", 0.2, f"deep in {goal.title}", "appraise:goal")
        # 44: the goal has stalled. Not gated on presence.
        if days >= GOAL_STALL_DAYS:
            return Episode("confused", 0.2, f"stuck on {goal.title}", "appraise:goalstall")

    # 45: here together, but quiet.
    if anyone:
        idle_min = (now - as_float(state.get("last_engaged_at"), now)) / 60.0
        if idle_min > IGNORED_AFTER_MIN:
            return Episode("sad", 0.16, "here together, but quiet", "appraise:ignored")

    empty_since = state.get("empty_since")
    if (
        not anyone
        and empty_since is not None
        and now - as_float(empty_since, now) > ALONE_APPRAISE_AFTER_S
    ):
        # 46: a missed regular. The tri-state guard is the "sad — miss Ryan"
        # -while-he-was-visible pathology (2026-06-09).
        for name, person in inputs.people.items():
            if person.cadence_days <= 0 or person.warmth <= ABSENCE_WARMTH_MIN:
                continue
            if person.identity_state in {"present", "uncertain"}:
                continue
            if person.last_seen is None:
                continue
            days = (now - person.last_seen) / 86400.0
            if days > ABSENCE_CADENCE_MULT * person.cadence_days:
                return Episode("sad", 0.2, f"miss {person.display or name}", "appraise:absence")
        # 47: alone at night, nobody missed.
        if hour >= NIGHT_APPRAISE_FROM or hour < NIGHT_APPRAISE_TO:
            return Episode("sleepy", 0.18, "winding down in the quiet", "appraise:night")

    # 48: a live curiosity.
    if inputs.curiosity_salience >= CURIOSITY_SALIENCE_MIN:
        question = truncate(inputs.curiosity_question, CURIOSITY_QUESTION_CHARS)
        nuance = f"still wondering: {question}" if question else "a question on my mind"
        return Episode("curious", 0.16, nuance, "appraise:curiosity")
    return None


def music_change(
    state: dict[str, Any], inputs: MoodInputs, now: float, *, vb: float, ab: float
) -> tuple[float, float] | None:
    """Rule 51: one impulse per liked/disliked track change.

    `last_track` is updated regardless of whether the charge cleared the floor,
    so a lukewarm track still consumes the change.
    """
    track = inputs.track
    if track is None or track == state.get("last_track"):
        return None
    previous = state.get("last_track")
    state["last_track"] = track
    if previous is None:
        return None
    label = inputs.track_label or track
    charge = as_float(inputs.charge(label))
    if abs(charge) < taste_floors(inputs)[1]:
        return None
    dv, da = charge * MUSIC_V_GAIN, charge * MUSIC_A_GAIN
    reason = f"into {label}" if charge > 0 else f"put off by {label}"
    nudge(state, dv, da, now=now, vb=vb, ab=ab, reason=reason, source="music")
    #: BRIEF 627: the one input of 626 that raises no episode pushes the fast
    #: layer itself, by its charge at the episodes' gain and music's own
    #: valence-to-arousal ratio, for the ARTIST: a run of one disliked
    #: artist's tracks builds.
    k = charge * FAST_EPISODE_GAIN
    push(state, k, k * MUSIC_A_GAIN / MUSIC_V_GAIN,
         cause=f"music:{slug(track.split('|', 1)[0]) or slug(label)}", now=now)
    return dv, da


def object_appraisal(
    state: dict[str, Any], inputs: MoodInputs, now: float, *, vb: float, ab: float
) -> Episode | None:
    """Rule 52: novelty in the room, seeded on first sight; BRIEF 484 (10): a
    class's last reaction is pressure on the next (was once an hour)."""
    objects = inputs.objects
    if objects is None:
        return None
    last = state.get("last_objects")
    state["last_objects"] = list(objects)
    seen_at = dict(state.get("object_seen_at") or {})
    #: BRIEF 829 (planning's ruling): an EMPTY `last_objects` beside an empty
    #: `object_seen_at` is "no baseline yet", as `None` is. Until 829 the
    #: input read the 200 oldest rows and was `()` on every tick, so the live
    #: row holds `[]` and `{}`; read as a baseline, the first tick after 829
    #: would have fired on every charged class in the room in turn. The first
    #: tick records the set and fires nothing; a class entering after it fires.
    unseeded = last is None or (not last and not seen_at)
    floor, _music, per_want = taste_floors(inputs)
    for cls, at in list(seen_at.items()):
        if pressure(as_float(at), now=now, weight=OBJECT_W,
                    half_life=OBJECT_HL_S) < 0.05:
            seen_at.pop(cls, None)
    state["object_seen_at"] = seen_at
    if unseeded:  # first observation only seeds: no startup burst
        return None
    fired: Episode | None = None
    for cls in objects:
        if cls in set(last):
            continue
        charge = as_float(inputs.charge(cls))
        if abs(charge) < floor:
            continue
        #: BRIEF 947b: on the new scale the last reaction holds with the
        #: class's own want times `per_want` (`taste.OBJECT_HOLD_PER_WANT`,
        #: today's OBJECT_W over a verdict's 0.7), so every taste is held as
        #: long as a one-verdict one was (half an hour), a deep one too.
        weight = OBJECT_W if per_want is None else per_want * abs(charge)
        held = (pressure(as_float(seen_at[cls]), now=now, weight=weight,
                         half_life=OBJECT_HL_S) if cls in seen_at else 0.0)
        if abs(charge) <= held:
            state["object_held"] = {"class": cls, "at": now, "held_by": OBJECT_BAR,
                                    "pressure": round(held, 4),
                                    "want": round(abs(charge), 4)}
            continue
        if charge > 0:
            tag = "affectionate" if charge >= OBJECT_AFFECTIONATE_AT else "happy"
        else:
            tag = "confused"
        intensity = clamp(
            abs(charge) * OBJECT_INTENSITY_K, OBJECT_INTENSITY_LO, OBJECT_INTENSITY_HI
        )
        episode = Episode(tag, intensity, f"{cls}", "object")
        raise_episode(state, tag, intensity, now=now, nuance=cls, source="object",
                      cause=f"object:{slug(cls)}")
        nudge(
            state,
            charge * OBJECT_V_GAIN,
            0.0,
            now=now,
            vb=vb,
            ab=ab,
            reason=f"{cls}",
            source="object",
        )
        seen_at[cls] = now
        state["object_seen_at"] = seen_at
        fired = episode
        break  # one class per tick: the same one-episode discipline as 1.5
    return fired


def dislike_capture(
    tag: str,
    intensity: float,
    nuance: str,
    *,
    objects: Sequence[str] = (),
    artist: str | None = None,
    track_label: str | None = None,
) -> tuple[str, str, float] | None:
    """Rule 57: a negative episode naming a thing becomes a taste write.

    Returns `(key, kind, imp)` for `taste.note(key, kind, imp, "episode")`, or
    None. The ledger write of the original is dropped (discrepancy 1); the
    taste write is the whole rule now.
    """
    if tag not in CAPTURE_TAGS or intensity < CAPTURE_MIN_INTENSITY:
        return None
    text = slug(nuance)
    imp = -clamp(intensity, CAPTURE_MIN_INTENSITY, CAPTURE_MAX_INTENSITY)
    for label, kind in (
        *((label, "object") for label in objects),
        *((label, "music") for label in (artist, track_label) if label),
    ):
        key = slug(label)
        if len(key) >= CAPTURE_LABEL_MIN_CHARS and _names(text, key):
            return key, kind, imp
    return None


def _names(text: str, key: str) -> bool:
    """Rule 57's "whole word, underscore to space": the label, not a fragment.

    `slug` has already turned underscores into spaces, so a multi-word label
    matches as a phrase and `clock` never matches `clockwork`.
    """
    return re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", text) is not None


def apply_day_offset(
    state: dict[str, Any], dv: float, da: float, why: str, now: float
) -> dict[str, Any]:
    """Rule 23: Becoming *sets* (never adds) the day offsets, in their ranges."""
    state["day_offset_v"] = clamp(as_float(dv), *DAY_OFFSET_V_RANGE)
    state["day_offset_a"] = clamp(as_float(da), *DAY_OFFSET_A_RANGE)
    state["day_offset_why"] = truncate(why, WHY_CHARS)
    state["day_offset_at"] = now
    state["why"] = truncate(why, WHY_CHARS)
    return state


# ------------------------------------------------------------------ readers


def read_inputs(
    store: StoreLike, now: float, *, charge: Callable[[str], float] | None = None
) -> MoodInputs:
    """What this box can see today. Every absent source fails open.

    `state.room_now` is the contract's row (`docs/contracts/store.md`, "state
    rows the gates read and write"): it carries `people`, `unknowns`,
    `camera_ok`, `names` and its own observation `ts`. It carries **no
    objects** -- objects are `entities` rows of kind `object` -- so rule 49's
    freshness gate is applied to the room row and the object list is read from
    `entities` behind it. The row is PERCEPTION's, written by `perception.room`
    and read through `common.read_room`. TASK 218: it was described here as a
    fixture's and read under the mind's own prefix, which is a row nothing
    writes; the bare-key fallback beside it is what kept this faculty working.
    """
    from . import taste as taste_engine  # local: taste imports nothing from mood

    resolve = charge or (lambda key: taste_engine.resolve(store, key))
    room = read_room(store)
    present: tuple[str, ...] | None = None
    unknowns = 0
    objects: tuple[str, ...] | None = None
    if isinstance(room, dict):
        observed = epoch(room.get("ts"))
        if observed is not None and now - observed <= ROOM_NOW_FRESH_S:
            names = room.get("names")
            present = tuple(str(n) for n in names) if isinstance(names, list) else ()
            unknowns = max(0, int(as_float(room.get("unknowns"))))
            if room.get("camera_ok"):
                objects = _entity_objects(store, now)
    #: **TASK 192 STEP 0a: `drives` IS PASSED HERE, AND UNTIL IT WAS, `$.drives`
    #: ON EVERY `mood_history` ROW WAS AN EMPTY OBJECT -- 3,103 of 3,103, from
    #: 2026-09-06T22:50:27Z to 2026-10-15T21:54:03Z, the entire life of the
    #: table** (censused by gx10-1 with `$.v`, `$.a`, `$.label` and `$.bored`
    #: populated 3103/3103 as the control: a field that exists and was never
    #: filled, not a reader looking in the wrong place).
    #:
    #: THE FAULT WAS HERE AND NOT AT THE WRITER, which is why the repair is one
    #: argument in a builder. `history_row` already writes
    #: `"drives": dict(state.get("drives") or {})`; `:595` initialises it empty
    #: and `integrate` fills it only `if inputs.drives is not None` -- and this
    #: constructor omitted the argument, so the field took its `None` default on
    #: every tick ever run. `MoodInputs.drives` was a declared field with NO
    #: PRODUCER: the `Gate.decide`-has-no-caller family hiding in a dataclass
    #: default, where nothing fails and nothing is logged.
    #:
    #: TWO CONSUMERS WERE READING THE EMPTINESS. The level series that would say
    #: whether `restless` ever crosses `QUIET_FLOOR` does not exist for those 39
    #: days (192 step 0's own hypothesis is unfalsifiable because of it), and
    #: `drives.chronic` (`drives.py:191`) has been taking a time-weighted mean
    #: over `row.get("drives") or {}` -- averaging empty dicts and reporting a
    #: number the whole time.
    #:
    #: Read from `state.mind.drives`, where `residents.drives_tick` writes
    #: `{"ts", "levels", "chronic"}`. Named in full rather than as `"drives"`
    #: even though `state_key` would prefix it either way: the bare spelling is
    #: what made `read_state(store, "room_now")` read a row nothing writes.
    #: Fails open to `None` like every other source here, which preserves the
    #: old behaviour exactly when the row is missing.
    drives_row = read_state(store, "mind.drives") or {}
    levels = drives_row.get("levels")
    #: TASK 212: the multiplier beside the levels, read from the SAME row in
    #: the same call, so the pair on a `mood_history` row is one reading. A
    #: missing key reads None (a store written before 212), not 1.0.
    row_mult = drives_row.get("circadian_mult")
    #: TASK 338: the growth need's denominator, off the SAME row in the same
    #: call, so the `competence` level and the counts it was computed from
    #: travel to the history row together.
    row_growth = drives_row.get("growth_sources")
    #: **TASK 324: `focus_goal` HAS A PRODUCER.** It was a declared field with
    #: no writer -- this constructor omitted it, so it took its `None` default
    #: on every tick ever run, and appraisals 43 (`focused`, "deep in <title>")
    #: and 44 (`confused`, "stuck on <title>") have therefore NEVER FIRED. The
    #: same shape as `drives` before task 192 step 0a: a field that exists,
    #: whose readers were written, and which nothing filled.
    #:
    #: Read through `goals.focus_goal`, which is the faculty's own answer to
    #: "explicit id, else the most recently progressed active goal" (s12's
    #: Focus rule), so this does not re-derive the pick. A row with no focus,
    #: an absent row and a withheld faculty all read `None`, which is what the
    #: appraisals already treat as "no goal to be deep in".
    #:
    #: `last_progressed` is converted to epoch seconds HERE, because `Goal`'s
    #: field is a float and the row's stamp is ISO: 43 and 44 are a days-since
    #: test, and a string there would compare as text.
    #:
    #: **BRIEF 626: THE TRACK HAS A PRODUCER.** `track=None` was written here
    #: since the port, so rule 51's impulse never fired. The track is the
    #: scrobbler's own PLAYING reading (`music.playing`, the brain's record of
    #: the zone, rule 50's freshness on its newest check), keyed `artist|title`
    #: and resolved in taste as "artist — title" (discrepancy 8).
    track, track_label = _track(store, now)
    return MoodInputs(
        focus_goal=_focus_goal(store),
        present=present,
        unknowns=unknowns,
        objects=objects,
        track=track,
        track_label=track_label,
        charge=resolve,
        floors=_taste_floors(store, taste_engine) if charge is None else None,
        people=_people(store),
        drives={str(k): as_float(v) for k, v in levels.items()}
        if isinstance(levels, dict) and levels else None,
        circadian_mult=float(row_mult) if isinstance(row_mult, (int, float)) else None,
        growth_sources=dict(row_growth) if isinstance(row_growth, dict) else None,
    )


def taste_floors(inputs: MoodInputs) -> tuple[float, float, float | None]:
    """BRIEF 947b: the inputs' `(object floor, music floor, hold per want)`,
    today's when they carry none (`None`: the hold is `OBJECT_W`)."""
    return inputs.floors or (OBJECT_MIN_CHARGE, MUSIC_MIN_CHARGE, None)


def _taste_floors(store: StoreLike, taste_engine: Any) -> tuple[float, float, float | None]:
    """BRIEF 947b: rule 52's and rule 51's floors on `resolve`'s value: the
    new scale's once the depth apply has run (`taste.floors`). Never raises."""
    try:
        state = taste_engine.load_standing(store)
    except Exception:  # noqa: BLE001 - an unread row is today's floors
        state = None
    return taste_engine.floors(state, old_object=OBJECT_MIN_CHARGE,
                               old_music=MUSIC_MIN_CHARGE)


def _focus_goal(store: StoreLike) -> Goal | None:
    """TASK 324: the focus goal as rules 43/44 want it, or None. Never raises.

    A LOCAL IMPORT, and deliberately: `mind.goals` imports `mind.agenda` which
    imports `mind.cooling`, and a module-level edge from mood onto that chain
    would make the affect engine depend on the agenda's imports to tick.
    """
    from . import goals as goals_engine

    try:
        goal = goals_engine.focus_goal(goals_engine.load(store))
    except Exception:  # noqa: BLE001 - a bad goals row never costs the tick
        log.warning("mood: the focus goal could not be read", exc_info=True)
        return None
    if goal is None:
        return None
    title = str(goal.get("title") or "")
    if not title:
        return None
    return Goal(title=title, last_progressed=epoch(goal.get("last_progressed")))


#: BRIEF 829: the store's lower bound on `last_seen` sits this far before the
#: freshness window, so a stamp at the window's edge (rounded to the
#: millisecond on the way in) is read and the window itself decides it.
OBJECT_SEEK_MARGIN_S = 1.0


def _entity_objects(store: StoreLike, now: float) -> tuple[str, ...] | None:
    """Rule 49: the object classes seen inside `ROOM_NOW_FRESH_S`, newest
    first, one per class. `None` when the store cannot be read.

    **BRIEF 829: THE FRESH ROWS, NOT THE 200 OLDEST.** This read was
    `kind = 'object' LIMIT 200` with no order, which is the 200 OLDEST object
    rows (`entities_kind`, rowid order): on gx10-1 12-05 the first 200 of
    374,892, last seen in September, so the window kept none and rule 52 never
    saw a thing in the room. It is now a range read on `last_seen` from the
    window's start, newest first, with no limit: a SEARCH of
    `entities_kind_last_seen (kind=? AND last_seen>?)` (migration 0022), on the
    live `sqlite_stat1` and without it. `last_seen` is the contract's stamp
    (`common.iso`, `perception/objects.py:_iso`), so the string bound is the
    time bound; the epoch test below still decides each row. A row with no
    `last_seen` is no longer read (none on gx10-1 12-05)."""
    since = iso(now - ROOM_NOW_FRESH_S - OBJECT_SEEK_MARGIN_S)
    try:
        rows = store.query("entities",
                           where={"kind": "object", "last_seen": {">=": since}},
                           order="last_seen desc")
    except Exception:  # noqa: BLE001
        return None
    labels: dict[str, None] = {}
    for row in rows:
        seen = epoch(row.get("last_seen"))
        if seen is None or now - seen > ROOM_NOW_FRESH_S:
            continue
        label = row.get("label")
        if label:
            labels.setdefault(str(label), None)
    return tuple(labels)


def _track(store: StoreLike, now: float) -> tuple[str | None, str | None]:
    """BRIEF 626, rules 50-51: the PLAYING track as `(artist|title, "artist —
    title")`, or `(None, None)`. Never raises.

    `music.playing` is the scrobbler's newest reading of the zone; a reading
    older than `MUSIC_FRESH_S` (the scrobbler stopped ticking) is not current.
    A LOCAL IMPORT for `_focus_goal`'s reason: the affect engine does not take
    on a faculty's import chain to tick.
    """
    from . import music

    try:
        playing = music.playing(store)
        checked = epoch((music.state_row(store).get("last_check") or {}).get("at"))
    except Exception:  # noqa: BLE001 - an unread row is no track
        log.warning("mood: the track could not be read", exc_info=True)
        return None, None
    if not playing or checked is None or now - checked > MUSIC_FRESH_S:
        return None, None
    artist, title = playing["artist"].strip(), playing["title"].strip()
    key = f"{artist}|{title}".lower()
    label = f"{artist} — {title}" if artist else title
    return key, label


def _people(store: StoreLike) -> dict[str, Person]:
    """BRIEF 626: `mind.people`'s records as rules 27, 42 and 46 read them,
    keyed by the record's key AND its display name in lower case, which is how
    the room names a person. Never raises; no row reads `{}`."""
    from . import people as people_engine

    try:
        records = (read_state(store, people_engine.STATE) or {}).get("people") or {}
    except Exception:  # noqa: BLE001 - a bad people row never costs the tick
        log.warning("mood: the people could not be read", exc_info=True)
        return {}
    out: dict[str, Person] = {}
    for key, rec in records.items() if isinstance(records, Mapping) else ():
        if not isinstance(rec, Mapping):
            continue
        person = Person(
            display=str(rec.get("display") or key),
            warmth=as_float(rec.get("warmth")),
            cadence_days=as_float(rec.get("cadence_days")),
            last_seen=epoch(rec.get("last_seen")),
            identity_state=str(rec.get("identity_state") or ""),
        )
        out.setdefault(str(key), person)
        out.setdefault(person.display.strip().lower(), person)
    return out


def _arrive(state: dict[str, Any], inputs: MoodInputs, name: str, *, now: float,
            vb: float, ab: float, tz: str) -> None:
    """BRIEF 626, rules 26-27: one arrival, nudged by the preset its warmth
    selects and paired with that preset's episode. Source `presence` (rule
    32's arrival spike: dominant about ten minutes, gone in about 25)."""
    person = inputs.people.get(name) or inputs.people.get(name.strip().lower())
    preset = arrival_preset(None if person is None else person.warmth)
    who = (person.display if person is not None else "") or name
    nudge(state, *PRESET_NUDGES[preset], now=now, vb=vb, ab=ab,
          reason=f"{who} is here", source="presence", tz=tz)
    tag, strength = ARRIVAL_EPISODES[preset]
    raise_episode(state, tag, strength, now=now, nuance=f"{who} is here",
                  source="presence", cause=f"{slug(who) or 'someone'}:arrival", tz=tz)


# --------------------------------------------------------------------- tick


@row_writer
def tick(
    store: StoreLike, now: float, *, inputs: MoodInputs | None = None, tz: str = DEFAULT_TZ
) -> dict[str, Any]:
    """One mood tick. Cadence: every 15 min (`jobs.yaml:35`, doc preamble).

    Order follows `mood.py`'s own: presence and departure, music, objects, the
    boredom ramps and their episode, the standing appraisal, the drives
    snapshot, then the derived label, stance and line, then the row and the
    history ledger.
    """
    inputs = inputs if inputs is not None else read_inputs(store, now)
    hour = local_hour(now, tz)
    anyone = bool(inputs.present) or inputs.unknowns > 0

    state = read_state(store, STATE)
    fresh = not state
    if not state:
        state = fresh_state(now, alone=not anyone, tz=tz)

    # empty_since (rule 12): any track, known or unknown, means company.
    if anyone:
        state["empty_since"] = None
    elif state.get("empty_since") is None:
        state["empty_since"] = now

    alone = state.get("empty_since") is not None and (
        now - as_float(state["empty_since"], now) >= ALONE_AFTER_S
    )
    bored, frust = bored_frustration(
        waking_idle_min(as_float(state.get("last_engaged_at"), now), now, tz), hour
    )
    vb = valence_baseline(
        alone=alone,
        bored=bored,
        frustration=frust,
        offset=as_float(state.get("valence_baseline_offset")),
        day_offset_v=as_float(state.get("day_offset_v")),
    )
    #: BRIEF 848 (2, 3): the slow return's setting, read once this tick, and
    #: the flatness of the waking minutes alone on the arousal baseline.
    returning = slow_return(store)
    alone_min = minutes_alone(state, now, tz)
    ab = arousal_baseline(
        hour, bored=bored, frustration=frust, day_offset_a=as_float(state.get("day_offset_a")),
        alone_min=alone_min, slow_return=returning,
    )
    state["alone_flat"] = round(alone_flat(alone_min, returning), 4)

    decay_state(state, now, vb=vb, ab=ab, slow_return=returning)  # BRIEF 848 (2)
    decay_episodes(state, now)
    maybe_clear_why(state, vb, ab)

    # Rule 28-29: departure, computed against the stored known set.
    previous = set(state.get("presence_prev") or [])
    current = set(inputs.present or ())
    if inputs.present is not None:
        left = previous - current
        if left:
            reason = "the room's quiet now" if not current else "someone headed out"
            nudge(state, *N_DEPARTURE, now=now, vb=vb, ab=ab, reason=reason, source="tick")
        #: BRIEF 626: rules 26-27's arrival presets, which had no caller. Each
        #: known name new since the last observed room is one arrival. The
        #: first tick a mood row ever has is a baseline, not an arrival (rule
        #: 52's "no startup burst").
        if not fresh:
            for name in sorted(current - previous):
                _arrive(state, inputs, name, now=now, vb=vb, ab=ab, tz=tz)
        state["presence_prev"] = sorted(current)
        # Rule 39: engagement resets on arrival, departure and track change.
        if current != previous:
            state["last_engaged_at"] = now
    if engaged_recently(state, now):
        state["last_engaged_at"] = now

    music_change(state, inputs, now, vb=vb, ab=ab)
    object_appraisal(state, inputs, now, vb=vb, ab=ab)

    # Rules 36-38, recomputed after the nudges so the ramps see this tick's idle.
    # BRIEF 626: waking idle only, so 06:00 resumes from the evening's value.
    bored, frust = bored_frustration(
        waking_idle_min(as_float(state.get("last_engaged_at"), now), now, tz), hour
    )
    state["bored"], state["frustration"] = bored, frust
    if frust > FRUST_EPISODE_AT:
        raise_episode(
            state,
            "angry",
            clamp(frust * FRUST_EPISODE_K, FRUST_EPISODE_LO, FRUST_EPISODE_HI),
            now=now,
            nuance="wound up, nothing's landing",
            source="appraise:frustrated",
            feed_fast=False,  # BRIEF 627: re-raised every tick, a state
        )
    elif bored >= BORED_LABEL_MIN:
        state["why"] = "nothing's pulling at me"

    verdict = standing_appraisal(state, inputs, now, tz=tz)
    if verdict is not None:
        raise_episode(
            state,
            verdict.tag,
            verdict.intensity,
            now=now,
            nuance=verdict.nuance,
            source=verdict.source,
            feed_fast=False,  # BRIEF 627: re-raised every tick, a state
        )

    if inputs.drives is not None:
        state["drives"] = dict(inputs.drives)
        state["drives_updated_at"] = now
    #: TASK 212, and SEPARATELY from `drives` above on purpose: a drives row
    #: can carry the multiplier with empty levels (a cold store ten minutes
    #: into a boot), and gating this on `inputs.drives` would have made the
    #: multiplier invisible exactly in the window where the levels are
    #: uninformative. `None` leaves the field as it was, which is 192 step 0a's
    #: lesson applied before it can happen again: a declared field whose
    #: producer never runs reads as "never measured" for the life of the table.
    if inputs.circadian_mult is not None:
        state["circadian_mult"] = float(inputs.circadian_mult)
    #: TASK 338, and SEPARATELY from `drives` above for 212's reason read one
    #: line up: the drives row carries the growth counts whether or not the
    #: levels are informative, and gating this on `inputs.drives` would hide
    #: the growth need's denominator in exactly the window where "has it ever
    #: had anything to read" is the question being asked.
    if inputs.growth_sources is not None:
        state["growth_sources"] = dict(inputs.growth_sources)

    # Derived, in the order the consumers read them.
    vb = valence_baseline(
        alone=alone,
        bored=bored,
        frustration=frust,
        offset=as_float(state.get("valence_baseline_offset")),
        day_offset_v=as_float(state.get("day_offset_v")),
    )
    #: BRIEF 627: from the FELT mood (slow plus fast), by the one derivation
    #: an event between ticks also uses.
    derive(state, now, tz=tz, hour=hour, bored=bored, frust=frust)
    #: **TASK 324: THE BASELINE BESIDE THE VALENCE, FROM THIS TICK'S OWN
    #: DERIVATION.** `valence` has always been on the row and `vb` never was,
    #: so "is the mood above its baseline" -- 6.1's "a bright mood", the gate
    #: on the goals faculty's agenda offer -- could not be answered by a reader
    #: of this row at all. A reader that recomputed rule 9 would be a second
    #: spelling of it reading a different clock: `alone` is an
    #: input to THIS tick and is not on the row, so the recomputation would
    #: silently use different terms.
    #:
    #: Written in the same statement block that derived it, which is 212's rule
    #: for `circadian_mult` -- the pair on one row is ONE reading. A row written
    #: before 324 carries no `valence_baseline`, and the goals offer reads that
    #: absence as ABSENT and fails closed rather than treating it as 0.0.
    state["valence_baseline"] = round(vb, 4)
    state["updated_at"] = now
    state["version"] = STATE_VERSION

    #: BRIEF 847: this tick's moves ride its history row, never the state row.
    moves = take_moves(state)
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    append_ledger(store, LEDGER_SOURCE, history_row(state, now, moves=moves), writer=WRITER)
    return state


def line_word(state: Mapping[str, Any]) -> str:
    """BRIEF 847: the word the line leads with -- the dominant episode's tag,
    else the felt valence's word (`feel_words`) -- as the prompt carries it."""
    top = str(state.get("suggested_emotion") or "")
    if top:
        return top
    valence = as_float(state.get("valence"), BASE_V)
    arousal = as_float(state.get("arousal"), CIRC_CENTER)
    return feel_words(valence, arousal).split(",", 1)[0]


def short_line(state: Mapping[str, Any] | None) -> str:
    """BRIEF 865 (amendment): the mood line in its SHORT form, from the one
    composer (`mood_line`): the mood's word and the layer underneath, with no
    cause note (the episode's nuance, the row's `why`) and no trend or its
    cause ("again and again"). For the position calls, muted against a turn.
    "" with no mood row. Pure."""
    if not isinstance(state, Mapping) or not state:
        return ""
    valence = as_float(state.get("valence"), BASE_V)
    arousal = as_float(state.get("arousal"), CIRC_CENTER)
    top = str(state.get("suggested_emotion") or "")
    return mood_line(valence=valence, arousal=arousal, lean=[core_tag(valence, arousal)],
                     why=None, episode=(top, None) if top else None)


def history_row(state: Mapping[str, Any], now: float, *,
                moves: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """Rule 71 (`mood.py:981-991`), re-derived as a `ledger` row.

    The file was "console-v2 M3 ... ~96/day; rotated by the nightly rhythm
    job"; the store never prunes (contract rule 2), so the rotation is gone and
    `drives.chronic` reads these rows back.
    """
    return {
        "event": "mood_history",
        "ts": now,
        "v": round(as_float(state.get("valence"), BASE_V), 4),
        "a": round(as_float(state.get("arousal")), 4),
        #: BRIEF 627: `v`/`a` are the FELT mood; its two layers beside it, so
        #: the console's series can draw slow, fast and felt from one row.
        "v_slow": round(slow_layer(state)[0], 4),
        "a_slow": round(slow_layer(state)[1], 4),
        "v_fast": round(as_float(state.get("fast_valence")), 4),
        "a_fast": round(as_float(state.get("fast_arousal")), 4),
        "label": state.get("label", ""),
        #: BRIEF 847: the line's leading word and its felt words, so a read
        #: of the series needs no recomputing (846 had to).
        "word": line_word(state),
        "feel": feel_words(as_float(state.get("valence"), BASE_V),
                           as_float(state.get("arousal"), CIRC_CENTER)),
        #: BRIEF 847: every nudge and episode this tick made (`note_move`).
        "moves": [dict(m) for m in moves],
        #: BRIEF 848 (3): the arousal the time alone took off the baseline.
        "alone_flat": round(as_float(state.get("alone_flat")), 4),
        "bored": round(as_float(state.get("bored")), 4),
        "r": round(readiness(state), 4),
        "drives": dict(state.get("drives") or {}),
        #: **THE NIGHT'S FIGURE, READABLE FROM ROWS** (task 212, item 4). These
        #: rows are append-only and already carry the three levels, so one key
        #: here turns "what is the need now" into "the need's level per hour
        #: with the multiplier beside it", which is what RYAN-DECISIONS 86's
        #: first-night read asks for and what the `state.mind.drives` row the
        #: brief named could never answer (it is overwritten every ten minutes
        #: and by morning holds one value).
        #:
        #: **`None` IS A READING AND NOT A MISSING NUMBER**: it says this row
        #: predates 212 or no drives row had been written yet. 1.0 says the
        #: knob was off or the hour was a daytime hour, which is a measurement.
        #: Collapsing the two would be the three-zeros fault (a zero meaning
        #: "not measured" beside zeros that were measured).
        "circadian_mult": _mult_or_none(state.get("circadian_mult")),
        #: **THE GROWTH NEED'S DENOMINATOR, ON THE ROWS THAT KEEP A SERIES**
        #: (task 338). `$.drives.competence` has read 0.0 on every one of
        #: these rows since the table was born, and until this key there was
        #: no way to tell rule 103's missing-ledger 0.0 from a goal stepped
        #: minutes ago -- the same reading for opposite facts, which is the
        #: three-zeros family. `None` is a reading and says this row predates
        #: 338 or no drives row had been written yet; `{goals: 0,
        #: curiosities: 0, newest_at: null}` says the ledger was read and was
        #: empty, which is a measurement.
        "growth_sources": _sources_or_none(state.get("growth_sources")),
    }


def _mult_or_none(value: Any) -> float | None:
    """`round(value, 4)` for a number, `None` for anything else."""
    return round(float(value), 4) if isinstance(value, (int, float)) else None


def _sources_or_none(value: Any) -> dict[str, Any] | None:
    """Task 338's trio for a dict, `None` for anything else.

    A COPY and not the state's own dict, because `history_row` builds a ledger
    payload that is appended and kept while the state row is mutated on the
    next tick -- the aliasing `"drives": dict(...)` above already guards
    against.
    """
    return dict(value) if isinstance(value, dict) else None


# Rule 23's day offset is NOT here, and mood has no nightly half. It runs as the
# `mood_integrate` faculty (`becoming.nightly_mood`, ORDER 42), which asks the
# model for the day's offsets and calls `mood.apply_day_offset` -- rule 23's own
# source line names becoming as the caller. The daily digest is the
# `daily_digest` faculty. The task 15 stub that stood here was removed in task 20
# Part B.1 once both existed.
